"""Local rebuild kit. Keep the original structured inputs, not a prebuilt database."""
from contextlib import closing
import json

from migration.sources import HOME, check, digest, packed
from . import adapters, domains, index, runner, skill

LOCK = HOME / "workspace.json"
ARCHIVE = HOME / "dist/graphics-mind-workspace.zip"
LOCAL = ("mind/*.py", "web/index.html", "web/app.js", "web/style.css",
         "migration/*.py", "knowledge/active.json", "registry/*.json", "registry/learning/*.json", "knowledge/diagnostics/*.json", "knowledge/versions/*/*.json", "knowledge/evolution/*.json",
         "knowledge/reviews/*/*/*.json", "evidence/baselines/*.json", "evidence/runs/*/record.json",
         "evidence/runs/**/*.png", "evidence/runs/*/**/*.json", "reports/cpu-acceptance.json", "reports/gpu-acceptance.json",
         "skills/graphics-mind/SKILL.md", "skills/graphics-mind/scripts/run.py")
GIF_VALIDATION = ("tools/gifkit/*.py", "schemas/*.schema.json", "tests/test_*.py",
                  "benchmark/scenes/BM-*/scene.json", "benchmark/results/gpu-*/performance-metrics.json",
                  "implementations/hlsl/*.hlsl")
ONLINE = ("tools/verify_sources.py", "tools/source_catalog.py")
GPU = ("benchmark/runners/gpu_runner.py", "benchmark/results/gpu-*/visual-metrics.json")
EXTRA = {"gif": ("benchmark/results/index.json", *GIF_VALIDATION, *ONLINE, *GPU),
         "gkd": (*adapters.FILES, *adapters.ASSESSMENT, "evolution/versions/index.json", "README.md",
                 "LICENSE-CONTENT", "reports/acceptance.json", "reports/performance/summary.json",
                 "shaders/wgsl/*.wgsl", runner.EXT_REPORT, runner.EXT_IMAGES)}


def read(root, name):
    path = (root / name).resolve()
    check(path.is_relative_to(root.resolve()) and path.is_file(), f"文件缺失或越界 {name}")
    return path.read_bytes()


def input_files(roots, m):
    data = {}
    for source, root in roots.items():
        inputs = m["inputs"][source]
        names = set(inputs)
        for pattern in (*runner.FILES[source], *EXTRA[source], f"tools/{source}.py"):
            files = list(root.glob(pattern))
            check(files, f"缺少独立工作区依赖 {source}/{pattern}")
            names.update(p.relative_to(root).as_posix() for p in files)
        for name in names:
            raw = read(root, name)
            check(name not in inputs or digest(raw) == inputs[name], f"来源已变化 {source}/{name}")
            data[f"knowledge/inputs/{source}/{name}"] = raw
    return data


def import_inputs(roots):
    import tempfile
    target = HOME / "knowledge/inputs"
    check(not target.exists(), "已存在输入，请在新的开发副本导入")
    target.parent.mkdir(exist_ok=True)
    _, m = index.verified(roots)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        from pathlib import Path
        base = Path(tmp)
        data = input_files(roots, m)
        for name, raw in data.items():
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        staged = base / "knowledge/inputs"
        local = {s: staged / s for s in roots}
        check(index.verified(local)[1] == m, "导入前后摘要不一致")
        if index.DB.exists():
            with closing(index.snapshot()) as db:
                check(index.meta(db, "manifest") == m, "导入与活动版本不一致")
        staged.rename(target)
    return dict(files=len(data), version=m["version"])


def build(roots):
    from .review import blocked
    _, m = index.verified(roots)
    check(not blocked(m), "禁止打包隔离领域")
    with closing(index.snapshot()) as db:
        check(index.meta(db, "manifest") == m, "索引与输入不一致，请先 index rebuild")
        index.archive_labs(db, m["version"])
    data = {}
    for pattern in LOCAL:
        for path in HOME.glob(pattern):
            name = path.relative_to(HOME).as_posix()
            data[name] = read(HOME, name)
    data.update(input_files(roots, m))
    data["README.md"] = (
        "# Graphics Mind · 本地独立工作区\n\n"
        "在此目录使用 Python 3.11+ 执行 `python -B -m mind workspace init`，"
        "再执行 `python -B -m mind workspace verify`。运行实验前执行 `python -B -m mind runtime build`。\n\n"
        "使用 `python -B -m mind web` 启动只读控制台，浏览器打开 http://127.0.0.1:8765/ 。\n\n"
        "GPU 可选。使用装有 wgpu 和 numpy 的 Python 执行 `python -B -m mind benchmark run all --gpu`。"
        "需支持 timestamp-query 的硬件。成功后查看 reports/gpu-latest.json，保留交付时的 GPU 记录。\n\n"
        "学习实时阴影可执行 python -B -m mind learn start --save，使用 learn resume 续学。个人学习库不包含在交付包内。\n\n"
        "变更后使用 `python -B -m mind workspace build` 备份工作区，保留 ZIP 和 SHA256。"
        "索引损坏时执行 `python -B -m mind workspace recover`，从 knowledge/active.json 恢复当前活动版本。"
        "用 `python -B -m mind workspace evidence` 核对历史证据。换机后 pending 列出的 CPU 项需复验，GPU 另测。\n\n"
        "knowledge/inputs 保存原始结构化输入，knowledge/versions 保存领域版本。"
        "许可见 knowledge/inputs/gif/LICENSE 和 knowledge/inputs/gkd/LICENSE-CODE、LICENSE-CONTENT。"
        "仅限本地使用，未审核对外分发。\n"
    ).encode()
    lock = dict(scope="local-only", version=m["version"], domains=m["domains"],
                manifest_sha256=digest(packed(m)), files={k: digest(v) for k, v in data.items()})
    data["workspace.json"] = packed(lock)
    return dict(scope=lock["scope"], version=m["version"], files=len(data), records=len(m["items"]),
                archive=ARCHIVE.relative_to(HOME).as_posix(), sha256=skill.write_archive(data, ARCHIVE))


def recover(roots):
    import shutil
    from uuid import uuid4
    saved = domains.saved()
    evidence(roots)
    with index.replacement(index.DB) as staged:
        result = index.rebuild(roots, staged, histories=saved["domains"], recovery=saved)
        check(domains.saved() == saved, "恢复期间活动清单已变化")
        if index.DB.exists():
            backup = index.DB.with_name(f"previous-{uuid4().hex}.sqlite")
            shutil.copyfile(index.DB, backup)
            result["backup"] = backup.name
    return result


def evidence(roots):
    from . import gpu
    checked_gpu = len(gpu.verify(roots["gif"])["runs"]) if gpu.REPORT.exists() else 0
    report = json.loads((HOME / "reports/cpu-acceptance.json").read_bytes())
    version = runner.current_runtime(roots)
    env = runner.environment()
    pending, seen = [], set()
    for item in report["runs"]:
        rec = runner.read_run(item["run_id"], item["kind"])
        runner.verify_run(rec, report, version)
        key = rec["key"]
        check(key == item["key"] and key not in seen and digest((runner.RUNS / item["run_id"] / "record.json").read_bytes()) == item["sha256"]
              and rec["status"] == item["status"], f"历史记录不符 {key}")
        seen.add(key)
        if rec["environment"] != env:
            pending.append(key)
    check(len(seen) == 110, "CPU 历史凭据不完整")
    return dict(historical_cpu="intact", checked=len(seen), historical_gpu_checked=checked_gpu, current_environment=env,
                reproducibility="revalidation_required" if pending else "environment_matches",
                pending=pending, device_measurement="not_run_by_this_check")


def manage(action, roots):
    if action == "recover":
        return recover(roots)
    if action == "evidence":
        _, m = index.verified(roots)
        check(domains.saved() == domains.anchor(m), "审批链与活动版本不一致")
        return dict(evidence(roots), reviews=m.get("reviews", {}))
    if action == "build":
        return build(roots)
    check(LOCK.is_file(), "请在解压后的独立工作区执行")
    check(all(root.resolve() == HOME / "knowledge/inputs" / s for s, root in roots.items()),
          "独立验收仅允许包内来源")
    lock = json.loads(LOCK.read_bytes())
    for name, sha in lock["files"].items():
        check(digest(read(HOME, name)) == sha, f"交付文件已变化 {name}")
    _, m = index.verified(roots, lock["domains"])
    if domains.ACTIVE.exists():
        check(domains.saved() == domains.anchor(m), "交付清单与活动版本不一致")
    check(digest(packed(m)) == lock["manifest_sha256"] and m["version"] == lock["version"],
          "重建清单与交付版本不一致")
    status = evidence(roots)
    if action == "init":
        check(not index.DB.exists(), "已有索引，停止初始化，请用 workspace verify 核对")
        index.rebuild(roots, histories=lock["domains"], expected=domains.state(index.DB), recovery=domains.anchor(m))
    with closing(index.snapshot()) as db:
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "索引损坏")
        check(index.meta(db, "manifest") == m, "活动索引与交付版本不一致")
    return dict(status="OK", mode="standalone", evidence=status, version=m["version"], files=len(lock["files"]) + 1,
                records=len(m["items"]), reviews={k: m.get("reviews", {}).get(k, {}).get("status", "candidate") for k in m["domains"]},
                unresolved=m["unresolved"])
