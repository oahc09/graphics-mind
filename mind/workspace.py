"""Local rebuild kit. Keep the original structured inputs, not a prebuilt database."""
from contextlib import closing
import json

from migration.sources import HOME, check, digest, packed
from . import adapters, index, runner, skill

LOCK = HOME / "workspace.json"
ARCHIVE = HOME / "dist/graphics-mind-workspace.zip"
LOCAL = ("mind/*.py", "web/index.html", "web/app.js", "web/style.css",
         "migration/*.py", "registry/*.json", "knowledge/diagnostics/*.json", "knowledge/versions/*/*.json", "knowledge/evolution/*.json",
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
    data["README.md"] = (
        "# Graphics Mind · 本地独立工作区\n\n"
        "在此目录使用 Python 3.11+ 执行 `python -B -m mind workspace init`，"
        "再执行 `python -B -m mind workspace verify`。运行实验前执行 `python -B -m mind runtime build`。\n\n"
        "使用 `python -B -m mind web` 启动只读控制台，浏览器打开 http://127.0.0.1:8765/ 。\n\n"
        "GPU 可选。使用装有 wgpu 和 numpy 的 Python 执行 `python -B -m mind benchmark run all --gpu`。"
        "需支持 timestamp-query 的硬件。成功后查看 reports/gpu-latest.json，保留交付时的 GPU 记录。\n\n"
        "knowledge/inputs 保存原始结构化输入，knowledge/versions 保存领域版本。"
        "许可见 knowledge/inputs/gif/LICENSE 和 knowledge/inputs/gkd/LICENSE-CODE、LICENSE-CONTENT。"
        "仅限本地使用，未审核对外分发。\n"
    ).encode()
    lock = dict(scope="local-only", version=m["version"], domains=m["domains"],
                manifest_sha256=digest(packed(m)), files={k: digest(v) for k, v in data.items()})
    data["workspace.json"] = packed(lock)
    return dict(scope=lock["scope"], version=m["version"], files=len(data), records=len(m["items"]),
                archive=ARCHIVE.relative_to(HOME).as_posix(), sha256=skill.write_archive(data, ARCHIVE))


def manage(action, roots):
    if action == "build":
        return build(roots)
    check(LOCK.is_file(), "请在解压后的独立工作区执行")
    check(all(root.resolve() == HOME / "knowledge/inputs" / s for s, root in roots.items()),
          "独立验收仅允许包内来源")
    lock = json.loads(LOCK.read_bytes())
    for name, sha in lock["files"].items():
        check(digest(read(HOME, name)) == sha, f"交付文件已变化 {name}")
    _, m = index.verified(roots, lock["domains"])
    check(digest(packed(m)) == lock["manifest_sha256"] and m["version"] == lock["version"],
          "重建清单与交付版本不一致")
    if action == "init":
        check(not index.DB.exists(), "已有索引，停止初始化，请用 workspace verify 核对")
        index.rebuild(roots, histories=lock["domains"], expected={})
    with closing(index.snapshot()) as db:
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "索引损坏")
        check(index.meta(db, "manifest") == m, "活动索引与交付版本不一致")
    return dict(status="OK", mode="standalone", version=m["version"], files=len(lock["files"]) + 1,
                records=len(m["items"]), reviews={k: m.get("reviews", {}).get(k, {}).get("status", "candidate") for k in m["domains"]},
                unresolved=m["unresolved"])
