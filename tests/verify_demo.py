"""Exercise the public README in a source-only offline directory."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

home = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "demo"
    for name in ("migration", "mind", "registry"):
        shutil.copytree(home / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))

    def run(command, success=True):
        bootstrap = ("import sys,runpy; "
                     "sys.addaudithook(lambda event,args: sys.exit(3) if event=='socket.connect' else None); "
                     "runpy.run_module('mind',run_name='__main__')")
        p = subprocess.run([sys.executable, "-B", "-E", "-s", "-c", bootstrap, *command.split(), "--json"],
                           cwd=root, capture_output=True)
        assert p.returncode == (0 if success else 1), (command, p.stderr)
        data = json.loads(p.stdout if success else p.stderr)
        assert data["scope"] == "demo" if success else "workspace init" in data["error"]
        return data

    assert run("--demo learn start")["goal"] == "visibility"
    assert run("--demo index rebuild")["records"] == 3
    assert run("--demo knowledge get PCSS")["primary"]["origin"]["record_id"] == "PCSS"
    assert run("--demo algorithm compare PCF PCSS")["evidence"]["data"]["visibility"]["PCSS"] == 4/7
    assert run("--demo graph trace PCSS")["trace"]["edges"][0]["end"] == "DEMO-01"
    db = root / ".local/mind.sqlite"
    db.write_bytes(b"previous")
    before = (root / ".local/demo.sqlite").read_bytes()
    for command in ("doctor", "index rebuild", "knowledge get PCSS"):
        run(command, False)
    assert db.read_bytes() == b"previous" and (root / ".local/demo.sqlite").read_bytes() == before
    print("Offline source demo OK | PCF 0, PCSS 4/7 | missing inputs preserve both indexes")
