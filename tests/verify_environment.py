"""M32. Simulate a different CPU without modifying the recorded evidence or real workspace."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HOME = Path(__file__).resolve().parents[1]
BOOT = """
from mind import runner
from mind.__main__ import main
env = dict(runner.environment(), cpu="M32 simulated CPU")
runner.environment = lambda: env
raise SystemExit(main())
"""


def run(home, *args, fail=False):
    proc = subprocess.run([sys.executable, "-B", "-E", "-s", "-X", "utf8", "-c", BOOT, *args, "--json"],
                          cwd=home, capture_output=True, timeout=180, encoding="utf8")
    if proc.returncode != int(fail):
        raise RuntimeError((args, proc.stderr, proc.stdout[:160]))
    return json.loads(proc.stderr if fail else proc.stdout)


def verify(home):
    for folder in ("mind", "migration", "registry", "knowledge", "evidence"):
        shutil.copytree(HOME / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__", "*.sqlite*"))
    (home / "reports").mkdir()
    for name in ("cpu-acceptance.json", "gpu-acceptance.json"):
        shutil.copyfile(HOME / "reports" / name, home / "reports" / name)
    active = home / "knowledge/active.json"
    saved = json.loads(active.read_bytes())["active"]
    assert run(home, "index", "rebuild")["version"] == saved["version"]
    result = run(home, "workspace", "evidence")
    assert result["historical_cpu"] == "intact" and result["reproducibility"] == "revalidation_required"
    assert result["current_environment"]["cpu"] == "M32 simulated CPU"
    assert result["checked"] == len(set(result["pending"])) == 110
    assert result["reviews"] == saved["reviews"]
    assert result["historical_gpu_checked"] == 5 and result["device_measurement"] == "not_run_by_this_check"
    print("Rebuilt on simulated CPU, 110 CPU pending, 5 historical GPU checked, no device measurement", flush=True)

    def snapshot():
        return hashlib.sha256((home / ".local/mind.sqlite").read_bytes()).digest(), active.read_bytes()

    before = snapshot()
    domain = "antialiasing"
    ledger = home / "knowledge/reviews" / domain / saved["domains"][domain][-1]
    approval = next(ledger.glob("000002-*.json"))
    signed = json.loads(next(ledger.glob("000001-*.json")).read_bytes())["proof"]
    report = json.loads((home / "reports/cpu-acceptance.json").read_bytes())
    lab = next(r for r in report["runs"] if r["key"] in signed)
    folder = home / "evidence/runs" / lab["run_id"]
    record = folder / "record.json"
    image = next(folder / a["path"] for a in json.loads(record.read_bytes())["artifacts"]
                 if a["path"].endswith(".png"))
    for label, path in (("approval", approval), ("record", record), ("image", image)):
        original = path.read_bytes()
        try:
            if path.suffix == ".json":
                path.write_text(json.dumps(dict(json.loads(original), note="altered")), encoding="utf8")
            else:
                path.write_bytes(original + b"!")
            error = run(home, "workspace", "evidence", fail=True)["error"]
            if path == approval:
                assert "审核" in run(home, "index", "rebuild", fail=True)["error"]
            assert snapshot() == before
            print(label, "rejected, snapshot preserved:", error, flush=True)
        finally:
            path.write_bytes(original)
    assert run(home, "domain", "status")["domains"] == saved["domains"]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
