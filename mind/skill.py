"""Build local snapshots only. Installed folders are managed by content hashes."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import zipfile

from migration.sources import HOME, check, digest, packed
from . import index

NAME = "graphics-mind"
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/run.py")
SOURCES = tuple(f"skills/{NAME}/{name}" for name in FILES)
ARCHIVE = HOME / "dist" / (NAME + ".zip")
STAMP = "install.json"


def bundle(roots, require_promoted=False):
    from .adapters import files
    from .review import blocked, statuses
    sources, fresh = index.verified(roots)
    check(not blocked(fresh), f"禁止打包隔离领域 {blocked(fresh)}")
    if require_promoted:
        check(set(statuses(fresh).values()) == {"promoted"}, "正式包要求全部领域已晋升")
        check(not fresh["unresolved"], "仍存在缺失引用")
        from .audit import cycles
        check(not any(cycles(src.edges) for src in sources.values()), "仍存在依赖环")
    with closing(index.snapshot()) as db:
        index.check_lessons(db)
        check(index.meta(db, "manifest") == fresh, "索引与输入不一致，请先 index rebuild")
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "索引损坏")
    data = {"core/.local/mind.sqlite": index.DB.read_bytes(),
            "core/offline.json": packed(dict(version=fresh["version"], scope="local-only", reviews=statuses(fresh)))}
    data.update({"core/planners/" + name: body for name, body in files(roots["gkd"]).items()})
    for name in FILES:
        data[name] = (HOME / "skills" / NAME / name).read_bytes()
    data["core/registry/learning/lessons.jsonl"] = index.LESSONS.read_bytes()
    for folder in ("mind", "migration"):
        for p in sorted((HOME / folder).glob("*.py")):
            data["core/" + folder + "/" + p.name] = p.read_bytes()
    for source, files in (("gif", ["LICENSE"]), ("gkd", ["LICENSE-CODE", "LICENSE-CONTENT"])):
        for file in files:
            data["licenses/" + source + "/" + file] = (roots[source] / file).read_bytes()
    data["NOTICE.md"] = (
        "# Graphics Mind · 本地查询副本\n\n"
        "此包仅供本机使用，未做对外分发审核。原始条目已加入索引、跨库映射和引用状态。\n\n"
        "- GIF 来源为 Graphics Intelligence Foundation contributors (2026)，见 licenses/gif/LICENSE。\n"
        "- GKD 来源为 Graphics Knowledge Distillation contributors (2026)，见 licenses/gkd/。"
        "原创知识使用 CC BY 4.0，https://creativecommons.org/licenses/by/4.0/ 。\n"
        "- 外部引用保留各自权利。未附第三方原件。选型和诊断规则的再分发许可待核实。\n"
    ).encode()
    data["checksums.json"] = packed({name: digest(body) for name, body in data.items()})
    return data, fresh["version"]


def write_archive(files, destination=ARCHIVE):
    with index.replacement(destination) as path:
        with zipfile.ZipFile(path, "w") as out:
            for name, body in sorted(files.items()):
                out.writestr(zipfile.ZipInfo(NAME + "/" + name), body, zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(path) as archive:
            check(archive.testzip() is None, "压缩包校验失败")
        sha = digest(path.read_bytes())
    with index.replacement(destination.with_suffix(".zip.sha256")) as path:
        path.write_text(sha + "  " + destination.name + "\n", encoding="ascii")
    return sha


def verify_install(target, owner):
    stamp = target / STAMP
    check(stamp.is_file() and not stamp.is_symlink(), "非本工具安装的副本")
    detail = json.loads(stamp.read_bytes())
    check(detail["owner"] == owner, "安装来源不同")
    paths = list(target.rglob("*"))
    check(all(not p.is_symlink() and p.resolve().is_relative_to(target) for p in paths), "副本中有外部链接")
    current = {p.relative_to(target).as_posix(): digest(p.read_bytes())
               for p in paths if p.is_file() and p != stamp}
    check(current == detail["files"], "副本含本地修改，停止覆盖")
    expected = {str(Path(key).parent.as_posix()) for key in current}
    expected |= {p.as_posix() for key in current for p in Path(key).parents}
    check(all(p.relative_to(target).as_posix() in expected for p in paths if p.is_dir()), "副本含额外目录")


def manage(action, destination, roots, require_promoted=False):
    if action == "build":
        check(destination is None, "build 输出至 dist/")
        files, version = bundle(roots, require_promoted)
        return dict(scope="local-only", version=version, archive="dist/" + ARCHIVE.name,
                    sha256=write_archive(files))
    check(destination is not None, "请指定技能父目录")
    parent = destination.resolve()
    target = parent / NAME
    check(not target.is_symlink() and target.resolve() == target, "安装位置不能是链接")
    for protected in [HOME, *(r for r in roots.values() if isinstance(r, Path))]:
        p = protected.resolve()
        check(not target.is_relative_to(p) and not p.is_relative_to(target), "目标与源项目重叠")
    owner = digest(os.path.normcase(str(HOME)).encode())
    if action == "install":
        check(not target.exists(), "目标已存在，请指定空位置或使用 update")
    else:
        verify_install(target, owner)
    if action != "uninstall":
        files, version = bundle(roots, require_promoted)
        files[STAMP] = packed(dict(owner=owner, files={k: digest(v) for k, v in files.items()}))
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        new = Path(tmp) / "new"
        old = Path(tmp) / "old"
        if action != "uninstall":
            for key, body in files.items():
                p = new / key
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(body)
            verify_install(new, owner)
        if action != "install":
            verify_install(target, owner)
            target.rename(old)
        if action != "uninstall":
            try:
                new.rename(target)
            except OSError:
                if old.exists():
                    old.rename(target)
                raise
    return dict(action=action, skill=NAME, target=str(target))
