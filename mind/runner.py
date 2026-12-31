"""Run local reference implementations in disposable working directories."""
from contextlib import closing
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

from migration.sources import HOME, check, digest, packed
from . import index

RUNTIME = HOME / ".local/cpu.zip"
RUNS = HOME / "evidence/runs"
FILES = {
    "gif": ("implementations/cpu/gifref/**/*.py", "laboratory/lab_runner.py", "laboratory/labs_extended.py",
            "benchmark/scenes/*.py", "benchmark/runners/run_benchmark.py", "benchmark/runners/bench_extra.py",
            "innovation/experiments/*.py", "LICENSE"),
    "gkd": ("gkd/__init__.py", "gkd/paths.py", "gkd/imageio.py", "gkd/metrics.py", "gkd/algorithms/**/*.py",
            "gkd/labs/*.py", "gkd/benchmarks/*.py", "gkd/extension.py", "LICENSE-CODE")
}
EXT_REPORT = "reports/extension/EXTENSION_REPORT.json"
EXT_IMAGES = "assets/renders/extension/*.png"


def extension_metrics(data):
    return {k: v for k, v in data.items() if k not in ("report", "elapsed_s")}


def prepare(roots):
    with closing(index.snapshot()) as db:
        m = index.meta(db, "manifest")
    jobs = {r["record_id"]: dict(kind="lab", source=r["source"], title=r["title"], historical=r["sha256"])
            for r in m["items"] if r["kind"] == "lab"}
    json_artifacts = {}
    for row in m["items"]:
        if row["kind"] != "lab":
            continue
        for asset in row["artifacts"]:
            if asset["path"].endswith(".json"):
                root = roots[row["source"]].resolve()
                path = (root / asset["path"]).resolve()
                check(path.is_relative_to(root), "实验引用越界")
                data = path.read_bytes()
                check(digest(data) == asset["sha256"], "历史 JSON 已变化，请重建索引")
                json_artifacts[asset["sha256"]] = digest(packed(json.loads(data)))
    for key, entry in jobs.items():
        source = entry["source"]
        path = (f"laboratory/experiments/{key}/experiment.json" if source == "gif"
                else f"reports/labs/{key.lower()}.json")
        check(digest((roots[source] / path).read_bytes()) == entry["historical"], f"实验目录已变化，请重建索引 {key}")
    for row in m["items"]:
        if row["kind"] != "innovation":
            continue
        key = row["record_id"]
        baseline = (roots["gif"] / row["result_path"]).read_bytes()
        check(digest(baseline) == row["result_sha256"], f"研究基线变化，请重建索引 {key}")
        jobs[key] = dict(kind="research", source="gif", historical_verdict=row["verdict"],
                         baseline=digest(packed(json.loads(baseline))), artifacts=row["artifacts"])
    previous = json.loads((roots["gif"] / "benchmark/results/index.json").read_bytes())["runs"]
    for path in sorted(roots["gif"].glob("benchmark/scenes/BM-*/scene.json")):
        scene = json.loads(path.read_bytes())
        key = scene["id"]
        check(key == path.parent.name and key not in jobs, f"场景 ID 异常 {key}")
        jobs[key] = dict(kind="benchmark", source="gif", title=scene["title"],
                         history=[r["run_id"] for r in previous if r["scene_id"] == key])
    summary = json.loads((roots["gkd"] / "reports/performance/summary.json").read_bytes())
    extensions = json.loads((roots["gkd"] / EXT_REPORT).read_bytes())["experiments"]
    check(set(extensions) == {f"EXT-{i:02}" for i in range(1, 6)}, "扩展实验清单变化")
    for key, data in extensions.items():
        prefix = key.lower().replace("-", "") + "_"
        images = []
        for image in sorted(roots["gkd"].glob(EXT_IMAGES)):
            if image.name.startswith(prefix):
                check(image.resolve().is_relative_to(roots["gkd"].resolve()), "扩展产物路径越界")
                images.append(dict(path=image.relative_to(roots["gkd"]).as_posix(), sha256=digest(image.read_bytes())))
        check(images and data["experiment"] == key, f"扩展基线不完整 {key}")
        jobs[key] = dict(kind="extension", source="gkd", title=data["title"], artifacts=images,
                         baseline=digest(packed(extension_metrics(data))))
    for name in summary["benchmarks"]:
        check(name not in jobs and re.fullmatch("[a-z0-9_]+", name), "基准名称异常")
        jobs[name] = dict(kind="benchmark", source="gkd", title=name, history=["reports/performance/" + name + ".json"])
    historical_gpu = [dict(id=r["scene_id"], run_id=r["run_id"]) for r in previous if r.get("kind") == "gpu"]
    hashes = {}
    with index.replacement(RUNTIME) as tmp:
        with zipfile.ZipFile(tmp, "w") as archive:
            for s, patterns in FILES.items():
                for pattern in patterns:
                    files = sorted(roots[s].glob(pattern))
                    check(files, f"缺少运行依赖 {s}/{pattern}")
                    for file in files:
                        check(file.resolve().is_relative_to(roots[s].resolve()), "引用越界")
                        name = s + "/" + file.relative_to(roots[s]).as_posix()
                        data = file.read_bytes()
                        hashes[name] = digest(data)
                        archive.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)
            info = dict(jobs=jobs, files=hashes, version=digest(packed(hashes)), index_version=m["version"],
                        historical_gpu=historical_gpu, json_artifacts=json_artifacts)
            archive.writestr(zipfile.ZipInfo("runtime.json"), packed(info))
        with zipfile.ZipFile(tmp) as archive:
            check(archive.testzip() is None, "CPU 运行包校验失败")
    return dict(version=info["version"], files=len(hashes), jobs=len(jobs), historical_gpu=historical_gpu)


def runtime(archive):
    info = json.loads(archive.read("runtime.json"))
    check(digest(packed(info["files"])) == info["version"], "运行包清单异常")
    return info


# Only import staged CPU modules, never the caller's working tree or site packages.
WORKER = """
import sys, os
kind, key, source = sys.argv[1:]
sys.path.insert(0, os.getcwd())
if source == "gif":
    if kind == "lab":
        sys.path.insert(0, "laboratory")
        from lab_runner import run_lab
        run_lab(key)
    elif kind == "research":
        from innovation.experiments.run_experiments import EXPERIMENTS, P
        P.save_results(key, dict(EXPERIMENTS)[key]())
    else:
        from benchmark.runners.run_benchmark import run_scene
        run_scene(key, "current")
elif kind == "lab":
    from gkd.labs import run_lab
    run_lab(key)
elif kind == "extension":
    from gkd import extension as ext
    ext._ensure_dirs()
    fn = {"EXT-01": ext.ext01_mc_estimators, "EXT-02": ext.ext02_nerf_volume,
          "EXT-03": ext.ext03_gaussian_splatting, "EXT-04": ext.ext04_procedural_assets,
          "EXT-05": ext.ext05_mobile_models}[key]
    ext._write_json(key + ".json", fn())
else:
    from gkd.benchmarks import run_benchmark
    run_benchmark(key)
"""


def collect(work, source, kind, key):
    def read(path):
        return json.loads((work / path).read_bytes())
    if kind == "extension":
        raw = read("reports/extension/" + key + ".json")
        images = sorted(work.glob(EXT_IMAGES))
        check(raw["experiment"] == key and images, "扩展实验编号或图像异常")
        return dict(status="passed" if raw["ok"] is True else "failed",
                    metrics=extension_metrics(raw), scope="CPU reference / analytical models"), images
    if kind == "research":
        raw = read("innovation/results/" + key + "/results.json")
        check(raw["verdict"] and raw["hypothesis"], "原型缺少假设或结论")
        return dict(status="measured", verdict=raw["verdict"], metrics=raw), [work / p for p in raw["artifacts"]]
    if kind == "lab":
        if source == "gif":
            directory = work / "laboratory/experiments" / key / "results"
            raw = read(directory / "results.json")
            paths = raw["artifacts"]
            ok = raw["status"] == "passed" and bool(raw["checks"]) and all(raw["checks"].values())
        else:
            raw = read("reports/labs/" + key.lower() + ".json")
            paths = sorted(set(raw.get("images", {}).values()) | set(raw.get("evidence", [])))
            ok = raw["ok"] is True
        check(raw["lab_id"] == key and raw.get("metrics"), "缺少实验指标或返回 ID 不匹配")
        result = dict(status="passed" if ok else "failed", metrics=raw["metrics"], checks=raw.get("checks", {}),
                      blockers=raw.get("blockers", []))
        return result, [work / p for p in paths]
    if source == "gif":
        directory = work / "benchmark/results/current"
        perf = read(directory / "performance-metrics.json")
        vis = read(directory / "visual-metrics.json")
        check(perf["scene_id"] == vis["scene_id"] == key, "场景不匹配")
        config = dict(resolution=perf["resolution"], algorithm=read(directory / "algorithm-config.json"))
        ms = perf["total_scene_cpu_ms"]
        check(len(ms["samples"]) == perf["runs"], "基准样本数不符")
        images = list(directory.rglob("*.png"))
        check(all((directory / n).is_file() for n in ("reference.png", "actual.png", "difference.png")), "缺少图像对照")
        return dict(status="measured", config=config, samples=perf["runs"], warmup=0,
                    time_ms=ms, metrics=vis["primary_metrics"], temporal=vis.get("temporal")), images
    raw = read("reports/performance/" + key + ".json")
    check(raw["name"] == key, "基准 ID 不匹配")
    return dict(status="passed" if raw["correctness_ok"] is True else "failed",
                config=raw["quality_config"], samples=raw["samples"], warmup=raw["warmup"],
                time_ms=raw["time_ms"], peak_memory_mb=raw["peak_memory_mb"], metrics=raw["result"]), []


def execute(archive, info, key, job):
    source, kind = job["source"], job["kind"]
    run = uuid.uuid4().hex
    folder = RUNS / run
    folder.mkdir(parents=True, exist_ok=False)
    env = environment()
    record = dict(run_id=run, key=key, source=source, kind=kind, environment=env,
                  contract=contract(info["version"], env),
                  runtime=info["version"], index_version=info["index_version"],
                  utc=datetime.now(timezone.utc).isoformat(), artifacts=[], gpu_ms=None)
    try:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            work = Path(tmp).resolve()
            for name, sha in info["files"].items():
                if not name.startswith(source + "/"):
                    continue
                dest = (work / name.split("/", 1)[1]).resolve()
                check(dest.is_relative_to(work), "运行包路径异常")
                data = archive.read(name)
                check(digest(data) == sha, f"运行依赖已变更 {name}")
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(data)
            proc = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", "-c", WORKER, kind, key, source],
                                  cwd=work, capture_output=True, timeout=300, encoding="utf8", errors="replace")
            check(proc.returncode == 0, (proc.stderr.strip().splitlines() or ["CPU 运行失败"])[-1].replace(str(work), "."))
            result, images = collect(work, source, kind, key)
            if kind == "benchmark":
                value = result["time_ms"]["median"]
                check(math.isfinite(value) and value > 0 and result["samples"] > 0, "无有效耗时样本")
            for image in sorted(images):
                check(image.resolve().is_relative_to(work) and image.is_file(), "输出路径异常")
                data = image.read_bytes()
                if image.suffix == ".json":
                    check(isinstance(json.loads(data), dict), "实验 JSON 产物无效")
                else:
                    check(image.suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"), "图像格式异常")
                relative = image.relative_to(work)
                dest = folder / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(image, dest)
                record["artifacts"].append(dict(path=relative.as_posix(), sha256=digest(data)))
            record.update(result)
            if kind in ("research", "extension"):
                if kind == "research":
                    record["historical_verdict"] = job["historical_verdict"]
                record["result_equal"] = digest(packed(result["metrics"])) == job["baseline"]
                record["artifacts_equal"] = sorted(record["artifacts"], key=lambda r: r["path"]) == sorted(
                    job["artifacts"], key=lambda r: r["path"])
                if kind == "extension" and not (record["result_equal"] and record["artifacts_equal"]):
                    record.update(status="failed", error="扩展实验指标或图像与历史基线不一致")
            json.dumps(record, allow_nan=False)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired, zipfile.BadZipFile) as exc:
        record.pop("metrics", None)
        record.update(status="failed", error=str(exc).replace(str(folder), "."))
    (folder / "record.json").write_bytes(packed(record))
    fields = ("key", "run_id", "status", "error", "verdict", "historical_verdict", "result_equal", "artifacts_equal")
    return {k: record[k] for k in fields if k in record}


def read_run(run, kind):
    check(re.fullmatch("[0-9a-f]{32}", run), "运行 ID 无效")
    folder = (RUNS / run).resolve()
    check(folder.is_relative_to(RUNS.resolve()), "运行目录异常")
    d = json.loads((folder / "record.json").read_bytes())
    check(d["run_id"] == run and d["kind"] == kind and d["status"] in ("passed", "measured"),
          "不能比较失败运行或不同类型的记录")
    for item in d["artifacts"]:
        path = (folder / item["path"]).resolve()
        check(path.is_relative_to(folder) and digest(path.read_bytes()) == item["sha256"],
              f"运行产物校验失败 {item['path']}")
    return d


def compare_lab(run):
    current = read_run(run, "lab")
    origin, result = index.run_baseline(current)
    def assets(r):
        return {item["path"]: item["sha256"] for item in r["artifacts"]}
    a, b = assets(origin), assets(current)
    differences = sorted(p for p in a.keys() | b.keys() if a.get(p) != b.get(p))
    formatting = []
    # PNG-only evidence must remain verifiable while a damaged runtime is being rebuilt.
    if any(p.endswith(".json") for p in differences) and RUNTIME.is_file():
        with zipfile.ZipFile(RUNTIME) as archive:
            known = runtime(archive).get("json_artifacts", {})
        for p in differences:
            if p.endswith(".json") and p in b and a.get(p) in known:
                body = json.loads((RUNS / run / p).read_bytes())
                if digest(packed(body)) == known[a[p]]:
                    formatting.append(p)
    old, new = result["metrics"], current["metrics"]
    changed = sorted(k for k in old.keys() | new.keys() if k not in old or k not in new or old[k] != new[k])
    return dict(key=current["key"], run_id=run, historical=origin["relative_path"],
                changed_metrics=changed, checks_equal=current["checks"] == result["checks"],
                changed_artifacts=[p for p in differences if p not in formatting], formatting_only=formatting,
                blockers=current.get("blockers", []))


def compare(a, b):
    check(a != b, "请选择两次不同运行")
    left, right = read_run(a, "benchmark"), read_run(b, "benchmark")
    for field in ("key", "source", "environment", "samples", "warmup", "config", "runtime"):
        check(left[field] == right[field], f"基准条件不一致 {field}")
    x, y = left["time_ms"]["median"], right["time_ms"]["median"]
    return dict(key=left["key"], runs=[a, b], median_cpu_ms=[x, y], delta_ms=y-x,
                metrics_equal=left["metrics"] == right["metrics"], gpu_ms=None)


def command(kind, action, params):
    if action == "compare" and kind == "lab":
        check(len(params) == 1, "请指定一个实验运行 ID")
        return compare_lab(params[0])
    if action == "compare":
        check(len(params) == 2, "需要两个运行 ID")
        return compare(*params)
    check(RUNTIME.exists(), "请先运行 python -m mind runtime build")
    with zipfile.ZipFile(RUNTIME) as archive:
        info = runtime(archive)
        jobs = {k: v for k, v in info["jobs"].items() if v["kind"] == kind}
        if kind == "extension" and action == "status":
            return dict(jobs=jobs, runtime=info["version"], scope="历史基线与 CPU 模型，无真机性能结论")
        if action == "list":
            return dict(jobs=jobs, historical_gpu=info["historical_gpu"])
        keys = sorted(jobs) if params == ["all"] else params
        check(keys and all(k in jobs for k in keys), f"未知或缺少 {kind} ID")
        results = [execute(archive, info, key, jobs[key]) for key in keys]
        return dict(runtime=info["version"], runs=results, failed=sum(r["status"] == "failed" for r in results))


def environment():
    return dict(python=platform.python_version(), cpu=platform.processor() or platform.machine(),
                os=platform.platform(), cores=os.cpu_count(), backend="Python CPU reference")


def contract(version, env):
    return digest(packed([version, WORKER, env]))


def current_runtime(roots):
    files = {}
    for source, patterns in FILES.items():
        root = roots[source].resolve()
        for pattern in patterns:
            for path in root.glob(pattern):
                check(path.resolve().is_relative_to(root), "运行依赖越界")
                files[source + "/" + path.relative_to(root).as_posix()] = digest(path.read_bytes())
    return digest(packed(files))


def verify_run(rec, report, version, *, fresh=False):
    recorded = rec['environment']
    check(rec["runtime"] == report["runtime"] == version and rec["index_version"] == report["index_version"]
          and rec.get("contract") == contract(version, recorded) and (not fresh or recorded == environment()),
          f"实验依赖或环境已变化，请执行 runtime refresh {rec['key']}")


def check_comparison(result):
    timings = {"LAB-010": {"cpu_timings_5steps"}, "LAB-04": {"render_ms", "spp2_render_ms"},
               "LAB-16": {"tile_bench_ms"}, "LAB-20": {"frame_scheduler_phases"}}
    key = result["key"]
    allowed = {"LAB-16": {"gpu_compute_runtime"}, "LAB-20": {"real_mobile_gpu_benchmark"}}
    check(result["checks_equal"] and set(result["changed_metrics"]) <= timings.get(key, set())
          and not result["changed_artifacts"]
          and all(b["component"] in allowed.get(key, set()) for b in result["blockers"]), str(result))


def refresh(roots):
    prepare(roots)
    with zipfile.ZipFile(RUNTIME) as archive:
        info = runtime(archive)
        report = dict(runtime=info["version"], index_version=info["index_version"], runs=[],
                      lab_comparison=[], benchmark_comparison=[])
        for key, job in sorted(info["jobs"].items()):
            kind = job["kind"]
            if kind not in ("lab", "benchmark"):
                continue
            row = execute(archive, info, key, job)
            check(row["status"] != "failed", str(row))
            path = RUNS / row["run_id"] / "record.json"
            report["runs"].append(dict(row, kind=kind, path=path.relative_to(HOME).as_posix(),
                                       sha256=digest(path.read_bytes())))
            if kind == "lab":
                result = compare_lab(row["run_id"])
                check_comparison(result)
                report["lab_comparison"].append(result)
            elif key in ("BM-02", "shadow_pcf"):
                other = execute(archive, info, key, job)
                result = compare(row["run_id"], other["run_id"])
                check(result["metrics_equal"], str(result))
                report["benchmark_comparison"].append(result)
    check(current_runtime(roots) == info["version"], "执行期间依赖已变化")
    with closing(index.snapshot()) as db:
        check(index.meta(db, "manifest")["version"] == info["index_version"], "执行期间索引已变化")
        index.archive_labs(db, info["index_version"])
    with index.replacement(HOME / "reports/cpu-acceptance.json") as tmp:
        tmp.write_bytes(packed(report))
    return dict(runtime=info["version"], runs=len(report["runs"]), labs=len(report["lab_comparison"]))
