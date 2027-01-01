"""Exercise intake and independent rebuild only in disposable workspace copies."""
import json
from contextlib import closing
import sqlite3
import subprocess
from pathlib import Path
import tempfile
from zipfile import ZipFile

from verify_delivery import ARCHIVE, PYTHON, run, unpack


def exercise(root):
    home = unpack(ARCHIVE, root / "original")
    run(home, "workspace", "init")
    proposal = home / "proposal.json"

    def ingest(*args, **options):
        return run(home, "ingest", *args, **options)

    def submit(kind, **extra):
        data = dict(title="Fixture " + kind, proposed_by="test-author", summary="Sampling notes " + kind,
                    license="fixture only", locator="SRC-GAMES101-HOME", gku_ids=["GKU-RASTER-0001"])
        if kind in ("source", "concept"):
            data = {k: data[k] for k in ("title", "summary", "proposed_by")}
        proposal.write_text(json.dumps(dict(data, **extra)), encoding="utf8")
        key = ingest(kind, proposal.name)["id"]
        assert ingest("validate", key)["status"] == "VALIDATED"
        return key

    def approve(key):
        ingest("review", key, "--reviewer", "test-reviewer", "--approve", "--comment", "fixture only")
        ingest("publish", key, "--actor", "test-editor", "--comment", "fixture only")

    paper = submit("paper", authors="Fixture", year=2026)
    run(home, "knowledge", "get", paper, fail=True)
    ingest("review", paper, "--reviewer", "TEST-AUTHOR", "--approve", "--comment", "self", fail=True)
    ingest("review", paper, "--reviewer", "test-reviewer", "--reject", "--comment", "missing evidence")
    ingest("publish", paper, "--actor", "test-editor", "--comment", "blocked", fail=True)
    course = submit("course", lectures=["Visibility", "Depth"])
    approve(course)
    units = run(home, "course", "get", course)["units"]
    assert len(units) == 2
    lecture = run(home, "course", "status", course)["lectures"][0]
    assert lecture["id"] == units[0]["id"] and lecture["title"] == "Visibility"
    assert run(home, "knowledge", "get", lecture["id"])["primary"]["data"] == lecture
    ingest("course", proposal.name, fail=True)
    assert run(home, "graph", "trace", course)["edges"][0]["end"] == "GKU-RASTER-0001"
    accepted = submit("paper", title="Reviewed paper", authors="Fixture", year=2026,
                      locator="10.1234/example-test")
    other = dict(json.loads(proposal.read_bytes()), title="Different paper title",
                 locator="https://doi.org/10.1234/EXAMPLE-test")
    proposal.write_text(json.dumps(other), encoding="utf8")
    assert "重复来源" in ingest("paper", proposal.name, fail=True)["error"]
    approve(accepted)
    source = submit("source", locator=accepted, license="fixture", authors="Fixture", excerpt="Test claim")
    approve(source)
    concept = submit("concept", domain="Raster", question="Where to sample?", reasoning="Fixture reason",
                     limitations="Fixture only", source_ids=[source], prerequisites=["GKU-RASTER-0001"],
                     courses=["GAMES101"])
    approve(concept)
    assert run(home, "knowledge", "get", "mind:" + concept)["review"] == "promoted"
    assert run(home, "knowledge", "dependencies", concept)["edges"][0]["end"] == "gkd:GKU-RASTER-0001"
    assert any(r["id"] == concept for r in run(home, "knowledge", "search", "Fixture",
                                               "--domain", "Raster")["hits"])
    assert run(home, "source", "verify")["mind"]["entries"] == 1
    assert len(run(home, "graph", "trace", concept)["edges"]) == 3
    ingest("rollback", source, "--actor", "test-editor", "--comment", "still cited", fail=True)
    with closing(sqlite3.connect(home / ".local/workspace.lock.sqlite")) as lock:
        lock.execute("BEGIN IMMEDIATE")
        assert "加锁" in run(home, "index", "rebuild", fail=True)["error"]
        assert ingest("show", concept)["status"] == "PUBLISHED"
    print("DOI deduplication, native source, concept and writer lock OK", flush=True)
    assert run(home, "library", "get", accepted)["data"]["year"] == 2026
    print("Isolation, independent review, paper, course and graph OK", flush=True)
    with ZipFile(home / "knowledge/datasets/images.zip") as z:
        (home / "image.png").write_bytes(z.read(z.namelist()[0]))
    image = submit("resource", file="image.png")
    (home / "image.png").unlink()
    approve(image)
    cpu = json.loads((home / "evidence/acceptance/cpu-acceptance.json").read_bytes())
    trial = submit("experiment", run_id=cpu["runs"][0]["run_id"])
    approve(trial)
    run(home, "runtime", "build")
    fresh = run(home, "benchmark", "run", "shadow_pcf")["runs"][0]
    retry = submit("experiment", title="New CPU trial", summary="New checkpoint", run_id=fresh["run_id"])
    ingest("review", retry, "--reviewer", "test-reviewer", "--approve", "--comment", "fixture")
    guarded = [home / f for f in ("knowledge/intake/events.jsonl", "knowledge/active.json", ".local/mind.sqlite")]
    before = [p.read_bytes() for p in guarded]
    batches = set((home / "evidence/records").iterdir())
    fail_replace = """
import os, sys
from mind import index
from mind.__main__ import main
replace = os.replace
def fault(src, dst):
    if dst == index.DB:
        raise OSError("injected replacement failure")
    return replace(src, dst)
os.replace = fault
sys.exit(main())
"""
    failed = subprocess.run([*PYTHON, "-c", fail_replace, "ingest", "publish", retry, "--actor", "test-editor",
                             "--comment", "fixture", "--json"], cwd=home, capture_output=True)
    assert failed.returncode and b"injected replacement failure" in failed.stderr, failed.stderr
    assert set((home / "evidence/records").iterdir()) == batches
    assert [p.read_bytes() for p in guarded] == before
    assert ingest("show", retry)["status"] == "APPROVED"
    ingest("publish", retry, "--actor", "test-editor", "--comment", "retry")
    print("Failed publication restored ledger, archive, SQLite and active pointer; retry OK", flush=True)
    assert ingest("release")["ok"]
    kit = unpack(home / "dist/graphics-mind-workspace.zip", root / "kit")
    run(kit, "workspace", "init")
    assert run(kit, "knowledge", "get", concept)["primary"]["origin"]["source"] == "mind"
    for key in (course, image, trial):
        assert run(kit, "knowledge", "get", key)["primary"]["origin"]["review_status"] == "reference"
    skill = unpack(home / "dist/graphics-mind.zip", root / "skill")
    assert run(skill, "knowledge", "get", course, skill=True)["primary"]["data"]["title"] == "Fixture course"
    assert run(skill, "knowledge", "get", concept, skill=True)["primary"]["data"]["source_ids"] == [source]
    run(skill, "ingest", "list", skill=True, fail=True)
    log = home / "knowledge/intake/events.jsonl"
    prior = log.read_bytes()
    ingest("rollback", course, "--actor", "test-editor", "--comment", "withdraw")
    run(home, "course", "get", course, fail=True)
    assert ingest("show", course)["status"] == "ROLLED_BACK"
    assert next(c for c in ingest("list")["candidates"] if c["id"] == course)["status"] == "ROLLED_BACK"
    current = log.read_bytes()
    anchor = (home / "knowledge/active.json").read_bytes()
    log.write_bytes(prior)
    assert "历史" in run(home, "index", "rebuild", fail=True)["error"]
    assert (home / "knowledge/active.json").read_bytes() == anchor
    log.write_bytes(current)
    run(home, "course", "get", course, fail=True)
    print("Archived resource, experiment, release, offline read and rollback OK", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        exercise(Path(folder))
