"""File-level inventory, separate from the searchable record manifest."""
import ast
from collections import Counter
import json
import os
from .datasets import Dataset
from pathlib import Path

from .sources import HOME, check, digest, packed

REPORT = HOME / "reports/assets.json"
GROUPS = {
    "knowledge": "knowledge principles visual composition optimization experience",
    "implementation": "implementations shaders algorithms",
    "experiment": "laboratory labs benchmark benchmarks",
    "research": "research-loop innovation evolution",
    "rules": "decision diagnosis",
    "registry": "sources registry graph schemas courses references",
    "tooling": "services bin tools pipeline gkd",
    "integration": "skills adapters",
    "evidence": "assets reports",
    "documentation": "docs governance tasks",
    "tests": "tests",
    "distribution": "dist",
}
FOLDERS = {name: group for group, names in GROUPS.items() for name in names.split()}
ROOTS = {"README.md", "AGENTS.md", "LICENSE", "LICENSE-CODE", "LICENSE-CONTENT",
         "CHANGELOG.md", "ROADMAP.md", "STATUS.md", "MASTER_PLAN.md", "index.html",
         ".gitignore", ".gitattributes", "CMakeLists.txt", "gkd.cmd"}
SKIP = {".git", "__pycache__", ".pytest_cache", ".venv", "node_modules", "build"}
CODE = {".py", ".cpp", ".hpp", ".mjs", ".js", ".cmd", ".java", ".frag", ".vert",
        ".glsl", ".comp", ".wgsl", ".hlsl", ".html"}
ROUTES = HOME / "registry/capabilities.json"


def classify(source, path):
    top = path.parts[0]
    group = FOLDERS.get(top, "project" if top in ROOTS else "unknown")
    if "results" in path.parts:
        group = "evidence"
    elif path.parts[:2] == ("evolution", "versions"):
        group = "snapshot"
    elif top == "gkd" and len(path.parts) > 1 and path.parts[1] in FOLDERS:
        group = FOLDERS[path.parts[1]]
    if top in ("sources", "references") or path.as_posix() in ("registry/sources.json", "registry/licenses.json"):
        action = "metadata-only"
    elif top == "dist" or path.suffix == ".sqlite" or (source == "gif" and top == "knowledge" and path.suffix == ".md"):
        action = "rebuild"
    elif group in ("snapshot", "evidence"):
        action = "preserve"
    elif group == "unknown":
        action = "review"
    else:
        action = "map"
    if source == "gif":
        license_ref = "LICENSE"
    elif path.suffix in CODE or path.name == "CMakeLists.txt":
        license_ref = "LICENSE-CODE"
    elif top in ("knowledge", "principles", "composition", "visual", "optimization", "experience",
                 "reports", "skills", "README.md", "AGENTS.md", "MASTER_PLAN.md") or path.parts[:2] == ("assets", "renders"):
        license_ref = "LICENSE-CONTENT"
    else:
        license_ref = "review"
    return group, action, license_ref


def commands(data, source):
    # Inspect argparse declarations without executing the old launchers.
    routes = json.loads(ROUTES.read_bytes())[source]
    result = {}
    for node in ast.walk(ast.parse(data)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_parser" and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "sub" and node.args and isinstance(node.args[0], ast.Constant)):
            continue
        name = node.args[0].value
        status, target, scope = routes.get(name, ("pending", None, "新增入口待核对"))
        result[name] = dict(line=node.lineno, target=target, status=status, scope=scope)
    check(result, "未识别到旧 CLI 入口")
    return result


def scan(source, root):
    root = root.resolve()
    check(root.is_dir(), f"缺少来源 {source}")
    rows, skipped, refs, cli = {}, [], {}, {}
    cli_path = "tools/gifkit/cli.py" if source == "gif" else "gkd/cli.py"
    registries = {"sources/registry.json": "sources"} if source == "gif" else {
        "registry/sources.json": "sources", "references/papers.json": "papers", "registry/licenses.json": "sources"}
    def fail(error):
        raise error
    native = isinstance(root, Dataset)
    tree = [(root, [], root.glob("**/*"))] if native else os.walk(root, onerror=fail)
    for base, dirs, files in tree:
        for name in list(dirs):
            folder = Path(base) / name
            if name in SKIP or name.startswith(".") or folder.is_symlink() or not folder.resolve().is_relative_to(root):
                dirs.remove(name)
                skipped.append(folder.relative_to(root).as_posix() + "/")
        for name in files:
            f = name if native else Path(base) / name
            name = f.name
            path = f.relative_to(root)
            rel = path.as_posix()
            if ((len(path.parts) == 1 and name not in ROOTS) or path.parts[0] not in ROOTS | FOLDERS.keys()
                    or name.startswith(".") and name not in ROOTS or f.suffix in (".pyc", ".pyo", ".key", ".pem")
                    or name in ("location.json", "credentials.json", "secrets.json") or (not native and f.is_symlink())):
                skipped.append(rel)
                continue
            data = f.read_bytes()
            kind, action, license_ref = classify(source, path)
            rows[rel] = dict(kind=kind, disposition=action, license_ref=license_ref,
                             bytes=len(data), sha256=digest(data))
            if rel == cli_path:
                cli = commands(data, source)
            if rel in registries:
                records = json.loads(data)[registries[rel]]
                entries = {r.get("id") or r.get("source_id"): {
                    k: r[k] for k in ("license", "license_name", "license_status", "usage_scope",
                                      "source_access", "access_status") if k in r} for r in records}
                check(None not in entries and len(entries) == len(records), f"{source}:{rel} 重复或缺失 ID")
                refs[rel] = entries
    if native and not cli:
        cli_path = "registry/capabilities.json"
        cli = {key: dict(line=None, status=status, target=target, scope=scope)
               for key, (status, target, scope) in json.loads(ROUTES.read_bytes())[source].items()}
    check(cli and set(refs) == set(registries), f"{source} 缺少 CLI 或来源表")
    if source == "gkd":
        check(refs["registry/sources.json"].keys() == refs["registry/licenses.json"].keys(), "GKD 来源与许可 ID 不符")
    for license_file in ({"LICENSE"} if source == "gif" else {"LICENSE-CODE", "LICENSE-CONTENT"}):
        check(license_file in rows, f"{source} 缺少 {license_file}")
    summary = dict(files=len(rows), bytes=sum(r["bytes"] for r in rows.values()),
                   cli=len(cli), routes=dict(Counter(row["status"] for row in cli.values())),
                   references={k: len(v) for k, v in refs.items()},
                   excluded=len(skipped))
    for field in ("kind", "disposition", "license_ref"):
        summary[field] = dict(Counter(r[field] for r in rows.values()))
    return dict(summary=summary, files=rows, excluded=sorted(skipped), cli=cli,
                cli_path=cli_path, external_metadata=refs)


def catalog(roots):
    sources = {name: scan(name, root) for name, root in roots.items()}
    return dict(version=digest(packed(sources)), sources=sources)


def changes(previous, current):
    def flatten(obj):
        return {s + ":" + path: row for s, src in obj["sources"].items() for path, row in src["files"].items()}
    a, b = flatten(previous), flatten(current)
    return dict(added=sorted(b.keys() - a.keys()), removed=sorted(a.keys() - b.keys()),
                changed=sorted(k for k in a.keys() & b.keys() if a[k] != b[k]))
