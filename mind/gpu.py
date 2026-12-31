"""Optional desktop GPU benchmarks, isolated from the standard-library CPU runtime."""
from contextlib import closing
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import uuid

from migration.sources import HOME, check, digest, packed
from . import index, runner, workspace

REPORT = HOME / "evidence/acceptance/gpu-acceptance.json"
SCENES = ("gpu-ggx-direct", "gpu-tonemap", "gpu-kawase", "gpu-shadow-pcf-vsm", "gpu-particle-update")
SCRIPT = "benchmark/runners/gpu_runner.py"
FILES = (SCRIPT, "implementations/cpu/gifref/**/*.py", "implementations/wgsl/*.wgsl")
WORKER = """
import sys
sys.path.insert(0, "benchmark/runners")
import gpu_runner as g
assert g.WARMUP == 3 and g.PASSES_MEASURED == 20
g.main()
"""


def inputs(root):
    files = {}
    for pattern in FILES:
        matches = sorted(root.glob(pattern))
        check(matches, f"缺少 GPU 依赖 {pattern}")
        for path in matches:
            name = path.relative_to(root).as_posix()
            files[name] = workspace.read(root, name)
    return files, digest(packed({k: digest(v) for k, v in files.items()}))


def baseline(root, key):
    return json.loads(workspace.read(root, f"benchmark/results/{key}/visual-metrics.json"))["primary_metrics"]


def error_values(metrics):
    values = {}
    for name, value in metrics.items():
        if "abs_diff" not in name and not name.startswith("mae"):
            continue
        if isinstance(value, dict):
            values.update({f"{name}/{k}": v for k, v in value.items()})
        else:
            values[name] = value
    return values


def evaluate(folder, key, reference):
    def read(name):
        if isinstance(folder, dict):
            return json.loads(runner.store.artifact(folder, name + ".json"))
        return json.loads((folder / (name + ".json")).read_bytes())

    perf, visual, env = read("performance-metrics"), read("visual-metrics"), read("environment")
    config = read("algorithm-config")
    check(perf["run_id"] == visual["run_id"] == key and perf["scene_id"] == visual["scene_id"],
          "场景与输出不符")
    device = perf["device"]
    check(perf["gpu_measurement_status"] == "measured" and "timestamp-query" in env["required_features"]
          and device["adapter_type"] in ("DiscreteGPU", "IntegratedGPU")
          and all(device[k] for k in ("gpu", "backend", "driver")), "缺少硬件计时或设备信息")
    timing = perf["gpu_time_ms"]
    values = timing["samples"]
    check(len(values) == perf["runs"] == 20 and all(math.isfinite(t) and t > 0 for t in values)
          and statistics.median(values) == timing["median"]
          and statistics.median(abs(t - timing["median"]) for t in values) == timing["mad"],
          "GPU 时间戳样本或统计异常")
    cpu = perf["cpu_reference_time_ms"]["median"]
    check(math.isfinite(cpu) and cpu > 0, "CPU 参考时间无效")
    metrics = visual["primary_metrics"]
    json.dumps(metrics, allow_nan=False)
    errors, actual = error_values(reference), error_values(metrics)
    check(any("max_abs_diff" in k for k in errors) and actual.keys() == errors.keys(), "误差基线字段不符")
    regressions = [k for k, v in errors.items() if not 0 <= actual[k] <= v + max(1e-9, v * 1e-6)]
    env.pop("timestamp", None)
    return dict(environment=dict(env, device=device), config=dict(parameters=config, quality=perf["quality"],
                resolution=perf["resolution"]), samples=len(values), warmup=3, gpu_ms=timing["median"],
                mad_ms=timing["mad"], cpu_ms=cpu, metrics=metrics, reference_errors=errors,
                regressions=regressions, metrics_equal=metrics == reference)


def execute(root, files, revision, version, key):
    run = uuid.uuid4().hex
    folder = runner.RUNS / run
    folder.mkdir(parents=True)
    record = dict(kind="gpu", source="gif", run_id=run, key=key, runtime=revision, index_version=version,
                  utc=datetime.now(timezone.utc).isoformat(), artifacts=[], status="failed")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            for name, data in files.items():
                target = work / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            python = HOME / ".local/gpu-env" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            proc = subprocess.run([str(python) if python.is_file() else sys.executable,
                                   "-I", "-B", "-X", "utf8", "-c", WORKER, "run", key],
                                  cwd=work, capture_output=True, timeout=300, encoding="utf8", errors="replace")
            check(proc.returncode == 0, (proc.stderr or proc.stdout or "GPU 执行失败")[-600:].replace(str(work), "."))
            out = work / "benchmark/results" / key
            for file in sorted(out.iterdir()):
                if file.suffix not in (".json", ".png"):
                    continue
                data = workspace.read(out, file.name)
                if file.suffix == ".png":
                    check(data.startswith(b"\x89PNG\r\n\x1a\n"), "GPU 输出图像无效")
                (folder / file.name).write_bytes(data)
                record["artifacts"].append(dict(path=file.name, sha256=digest(data)))
            check(all((folder / name).is_file() for name in ("actual.png", "reference.png", "difference.png")),
                  "缺少 GPU 对照图像")
            record.update(evaluate(folder, key, baseline(root, key)))
            check(not record["regressions"], f"超过历史误差 {record['regressions']}")
            record["status"] = "measured"
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        record["error"] = str(exc)
    data = packed(record)
    (folder / "record.json").write_bytes(data)
    return dict(sha256=digest(data), **{k: record[k] for k in
                ("run_id", "key", "status", "error", "gpu_ms", "mad_ms", "metrics_equal") if k in record})


def verify(root):
    report = json.loads(REPORT.read_bytes())
    check(not report["failed"] and report["runtime"] == inputs(root)[1]
          and [r["key"] for r in report["runs"]] == list(SCENES),
          "GPU 依赖或场景已变化，请重新复跑")
    for item in report["runs"]:
        rec = runner.read_run(item["run_id"], "gpu")
        check(runner.store.archived_digest(item["run_id"]) == item["sha256"]
              and all(rec[k] == v for k, v in item.items() if k != "sha256")
              and rec["runtime"] == report["runtime"] and rec["index_version"] == report["index_version"],
              "GPU 记录不一致")
        checked = evaluate(rec, rec["key"], baseline(root, rec["key"]))
        check(not checked["regressions"] and all(rec[k] == v for k, v in checked.items()), "GPU 证据不一致")
    return report


def command(root, action, params):
    if action == "compare":
        check(len(params) == 2 and params[0] != params[1], "请选择两个不同的 GPU 运行 ID")
        a, b = (runner.read_run(run, "gpu") for run in params)
        for k in ("key", "environment", "runtime", "config", "samples", "warmup"):
            check(a[k] == b[k], f"GPU 基准条件不一致 {k}")
        return dict(key=a["key"], runs=params, median_gpu_ms=[a["gpu_ms"], b["gpu_ms"]],
                    delta_ms=b["gpu_ms"] - a["gpu_ms"], metrics_equal=a["metrics"] == b["metrics"])
    if action == "list":
        return dict(jobs=SCENES, required=["wgpu", "numpy", "timestamp-query"])
    keys = SCENES if params == ["all"] else params
    check(keys and all(k in SCENES for k in keys), "未知或缺少 GPU 场景")
    files, revision = inputs(root)
    with closing(index.snapshot()) as db:
        manifest = index.meta(db, "manifest")
    for name, data in files.items():
        if name.endswith(".wgsl"):
            check(digest(data) == manifest["inputs"]["gif"].get(name), f"着色器与快照不一致 {name}")
    runs = [execute(root, files, revision, manifest["version"], key) for key in keys]
    report = dict(runtime=revision, index_version=manifest["version"], runs=runs,
                  failed=sum(r["status"] != "measured" for r in runs))
    if params == ["all"] and not report["failed"]:
        target = HOME / "reports/gpu-latest.json" if workspace.LOCK.exists() else REPORT
        if target == REPORT:
            runner.store.publish(item["run_id"] for item in runs)
        with index.replacement(target) as path:
            path.write_bytes(packed(report))
    return report
