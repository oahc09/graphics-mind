"""M38 black-box checks. All writes, including fault injection, stay in temporary copies."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen
import zipfile


ARCHIVE = Path(__file__).resolve().parents[1] / "dist/graphics-mind-workspace.zip"
PYTHON = [sys.executable, "-B", "-E", "-s", "-X", "utf8"]
DOMAIN = "antialiasing"
FIELDS = ("version", "topic", "domain_version", "domain_reviews", "review", "summary",
          "constraints", "members", "levels", "primary")


def unpack(archive, target):
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix(".zip.sha256").read_text().split()[0] == sha
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    home = target / "graphics-mind"
    assert list(target.iterdir()) == [home] and not (home / ".local/mind.sqlite").exists()
    print(archive.name, sha, flush=True)
    return home


def run(home, *args, skill=False, fail=False):
    entry = ["scripts/run.py"] if skill else ["-m", "mind"]
    proc = subprocess.run([*PYTHON, *entry, *args, "--json"], cwd=home, timeout=240,
                          capture_output=True, encoding="utf8")
    if proc.returncode != int(fail):
        raise RuntimeError((args, proc.stderr, proc.stdout[:160]))
    return json.loads(proc.stderr if fail else proc.stdout)


def parity(home, baseline):
    release = run(home, "skill", "build", "--require-promoted")
    assert release["version"] == baseline["version"]
    skill = unpack(home / release["archive"], home.parent.parent / "skill")
    assert "只读" in run(skill, "domain", "rollback", DOMAIN, skill=True, fail=True)["error"]
    with subprocess.Popen([*PYTHON, "-m", "mind", "web", "--port", "0"], cwd=home,
                          stdout=subprocess.PIPE, encoding="utf8") as service:
        try:
            url = service.stdout.readline().strip().split()[-1]
            assert url.startswith("http://127.0.0.1:")
            with urlopen(url + "api/catalog", timeout=15) as response:
                catalog = json.load(response)
            assert catalog["version"] == baseline["version"]
            assert {"GGX", "IBL", "PCF", "PCSS", "TAA", "VSM"} <= catalog["topics"].keys()
            for topic, mapping in catalog["topics"].items():
                args = "knowledge", "get", topic
                cli = run(home, *args)
                offline = run(skill, *args, skill=True)
                with urlopen(url + "api/get?q=" + topic, timeout=15) as response:
                    web = json.load(response)
                for field in FIELDS:
                    assert cli[field] == web[field] == offline[field], (topic, field)
                assert cli["version"] == baseline["version"] and cli["review"] == "promoted"
                assert cli["domain_version"] == catalog["reviews"][mapping["domain"]]["version"]
                assert cli["members"] == mapping and cli["primary"]["data"]["id"] == mapping["gif"]
                print("parity", topic, mapping["gif"], mapping["gkd"], flush=True)
        finally:
            service.terminate()


def recover(home, expected):
    db = home / ".local/mind.sqlite"
    damaged = b"M38 invalid SQLite fixture"
    db.write_bytes(damaged)
    result = run(home, "workspace", "recover")
    assert (db.parent / result["backup"]).read_bytes() == damaged
    assert result["version"] == expected["version"]
    assert run(home, "knowledge", "get", "TAA") == expected
    print("recovered", result["version"], expected["review"], flush=True)


def exercise(root):
    home = unpack(ARCHIVE, root / "original")
    baseline = run(home, "workspace", "init")
    parity(home, baseline)
    original = run(home, "knowledge", "get", "TAA")
    state = run(home, "domain", "status")
    recover(home, original)
    assert run(home, "workspace", "verify") == baseline

    patch = root / "revision.json"
    after = original["summary"] + " [M38 temporary recovery test]"
    patch.write_text(json.dumps({"gif:A22-TAA": {"summary": after}}), encoding="utf8")
    draft = run(home, "domain", "revise", DOMAIN, "--version", original["domain_version"], "--patch", str(patch))
    diff = run(home, "domain", "diff", DOMAIN, "--version", draft["version"])
    assert diff["changes"] == {"gif:A22-TAA": {"summary": {"before": original["summary"], "after": after}}}
    assert not (diff["evidence_changed"] or diff["mapping_changed"] or diff["upstream_changed"])
    print("revision", json.dumps(diff, ensure_ascii=False), flush=True)
    run(home, "domain", "activate", DOMAIN, "--version", draft["version"])
    edited = run(home, "knowledge", "get", "TAA")
    assert edited["summary"] == after and edited["review"] == "candidate"
    assert edited["domain_version"] == draft["version"] and edited["version"] != original["version"]
    assert "晋升" in run(home, "skill", "build", "--require-promoted", fail=True)["error"]
    backup = run(home, "workspace", "build")
    assert backup["version"] == edited["version"]
    recover(home, edited)

    restored = unpack(home / backup["archive"], root / "restored")
    assert run(restored, "workspace", "init")["version"] == edited["version"]
    assert run(restored, "knowledge", "get", "TAA") == edited
    for copy in (home, restored):
        rollback = run(copy, "domain", "rollback", DOMAIN)
        assert rollback["current"] == original["domain_version"] and rollback["review"] == "promoted"
        assert run(copy, "domain", "status") == state
        assert run(copy, "knowledge", "get", "TAA") == original
    assert run(home, "workspace", "verify") == baseline
    print("M38 PASS", original["version"], flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("请在未启用 -O 的环境中执行验收")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
