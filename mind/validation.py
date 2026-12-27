"""Run GIF's read-only knowledge checks on active bodies in a temporary tree."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from migration.sources import check, digest, packed
from . import runner, workspace

SCRIPT = """
import io, json, sys
from contextlib import redirect_stdout
from types import SimpleNamespace
sys.path.insert(0, "tools")
from gifkit import cli, validate
with redirect_stdout(io.StringIO()) as out:
    cli.cmd_knowledge(SimpleNamespace(action="audit", json=True))
result = json.loads(out.getvalue())
result.update(errors=[], warning_details=[])
if result["validate_errors"] or result["warnings"]:
    errors, warnings, stats = validate.validate_all()
    result.update(errors=errors, warning_details=warnings)
print(json.dumps(result))
"""


def validate(src, manifest):
    names = set(src.files)
    for pattern in workspace.GIF_VALIDATION + runner.FILES["gif"]:
        names.update(p.relative_to(src.root).as_posix() for p in src.root.glob(pattern))
    hashes = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        for name in sorted(names):
            target = (work / name).resolve()
            check(target.is_relative_to(work), f"校验文件越界 {name}")
            data = workspace.read(src.root, name)
            sha = digest(data)
            check(name not in src.files or src.files[name] == sha, f"校验时来源已变化 {name}")
            hashes[name] = sha
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        # Preserve evidence bytes. Only replace knowledge covered by an active domain.
        for row, body in src.docs.values():
            if not row.get("domain_version"):
                continue
            name = row["relative_path"]
            check(name in hashes and name.startswith("knowledge/"), f"领域记录路径无效 {name}")
            path = work / name
            if "position" in row:
                records = json.loads(path.read_bytes())
                records[row["position"]] = body
                body = records
            data = packed(body)
            path.write_bytes(data)
            hashes[name] = digest(data)
        for item in manifest["items"]:
            alias = item.get("alias")
            if item["source"] == "gif" and alias in manifest.get("shader_overrides", {}):
                name = item["relative_path"]
                check(name in hashes, "修订着色器不在校验范围")
                data = manifest["shader_overrides"][alias].encode()
                (work / name).write_bytes(data)
                hashes[name] = digest(data)
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", SCRIPT],
                              cwd=work, capture_output=True, timeout=120)
        check(proc.returncode == 0, proc.stderr.decode("utf8", "replace")[-800:])
        result = json.loads(proc.stdout)
    expected = manifest["counts"]["gif"]
    stats = result["stats"]
    check(stats["knowledge_records"] == expected["knowledge"] and stats["relationships"] == expected["edges"]
          and stats["labs"] == expected["labs"] and stats["sources"] == expected["library"]["source"],
          "校验副本记录范围与清单不一致")
    failed = result["validate_errors"]
    return dict(result, version=manifest["version"], validation_sha256=digest(packed(hashes)),
                status="FAILED" if failed else "WARN" if result["warnings"] else "OK", failed=failed,
                scope="GIF 活动知识及证据文件校验，测试引用仅核对定义，GPU 数据取自历史记录")
