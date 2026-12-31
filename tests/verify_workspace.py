"""Exercise the actual local delivery archive without sibling repositories."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
from urllib.request import urlopen

archive = Path(__file__).resolve().parents[1] / "dist/graphics-mind-workspace.zip"


def dataset(group, name, source, change=None):
    file = home / f"knowledge/datasets/{group}.jsonl"
    lines = file.read_bytes().splitlines(keepends=True)
    for n, line in enumerate(lines):
        row = json.loads(line)
        if (row["source"], row["path"]) == (source, name):
            if change:
                row["data"] = change(row["data"])
                lines[n] = json.dumps(row, ensure_ascii=False).encode() + b"\n"
                file.write_bytes(b"".join(lines))
            return row["data"]
    raise AssertionError(name)


def run(*args, fail=False, skill=False):
    command = ["scripts/run.py"] if skill else ["-m", "mind"]
    p = subprocess.run([sys.executable, "-B", "-E", "-s", *command, *args, "--json"],
                       cwd=install if skill else home, capture_output=True, encoding="utf8", timeout=120)
    if p.returncode != int(fail):
        raise RuntimeError((args, p.stderr, p.stdout[:150]))
    return json.loads(p.stderr if fail else p.stdout)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    home = root / "graphics-mind"
    install = root / "离线技能" / "graphics-mind"
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix(".zip.sha256").read_text().split()[0] == sha
    with zipfile.ZipFile(archive) as z:
        z.extractall(root)
    db = home / ".local/mind.sqlite"
    assert list(root.iterdir()) == [home] and not db.exists()
    baseline = run("workspace", "init")
    print("init", baseline, flush=True)
    assert run("workspace", "verify") == baseline
    for module in ("source_catalog", "verify_sources"):
        assert dataset("implementations", f"tools/{module}.py", "gif")
    assert not (home / "knowledge/inputs").exists()
    assert "未登记" in run("source", "verify", "--online", "--only", "unknown", fail=True)["error"]
    assert run("index", "rebuild")["version"] == baseline["version"]
    assert run("domain", "status")["review"] == baseline["reviews"]
    if "candidate" in baseline["reviews"].values():
        assert "全部领域已晋升" in run("skill", "build", "--require-promoted", fail=True)["error"]
    if set(baseline["reviews"].values()) == {"promoted"}:
        assert run("skill", "build", "--require-promoted")["version"] == baseline["version"]
        for rule, task in (("DIAG-020", "EXT-05"), ("DIAG-021", "EXT-04")):
            result = run("diagnose", "--id", rule)["diagnoses"][0]
            assert not result["unresolved"] and all(c["local_reference"]["experiment"] == task
                    and c["upstream_missing"] and "experience" not in c for c in result["candidates"])
    vsm = run("knowledge", "get", "VSM")
    assert "M2=E[Z²]" in vsm["summary"] and "d=z-bias-M1" in vsm["primary"]["data"]["pseudocode"]
    assert "location = 1) in float vReceiverDepth" in vsm["implementations"][0]["code"]
    ggx = run("knowledge", "get", "GKU-MAT-0002")
    assert "(1-f0)*(1-vh)^5" in ggx["primary"]["data"]["pseudocode"]
    assert set(ggx["implementation_variants"]) == {"gif", "gkd"}
    assert "各一次" in run("knowledge", "get", "IBL")["summary"]
    taa = run("knowledge", "get", "TAA")
    shader = next(x["code"] for x in taa["implementations"] if x["source"] == "gkd")
    assert "mn = texture(uCurrent" in shader and "mx = mn;" in shader
    metrics = run("lab", "get", "LAB-009")["results"]["metrics"]["mean_mae_frames_4_11"]
    assert all(f"{x:.6f}" in taa["primary"]["data"]["numerical_analysis"]["error_bounds"] for x in metrics.values())
    print("domain corrections and release checks OK", flush=True)
    assert run("evolution", "status")["upstream_version"] == 0
    assert run("evolution", "stale")["count"] == 0
    audit = run("audit")
    assert audit["version"] == baseline["version"]
    assert audit == json.loads((archive.parents[1] / "evidence/acceptance/migration-summary.json").read_bytes())
    print("standalone knowledge and graph audit OK", audit["knowledge"], audit["edges"], flush=True)
    gif = audit["gif_validation"]
    assert gif["status"] == "OK" and gif["stats"]["knowledge_records"] == 528
    measurement = home / "knowledge/datasets/experiments.jsonl"
    original = measurement.read_bytes()
    try:
        dataset("experiments", "benchmark/results/gpu-ggx-direct/performance-metrics.json", "gif", lambda _: {})
        result = subprocess.run([sys.executable, "-B", "-E", "-s", "-m", "mind", "knowledge", "validate", "--json"],
                                cwd=home, capture_output=True, timeout=120)
        assert result.returncode == 1 and any("A11-GGX" in msg and "V4" in msg
                                             for msg in json.loads(result.stdout)["errors"])
    finally:
        measurement.write_bytes(original)
    print("GIF validation and invalid V4 evidence detection OK", flush=True)
    generated = run("report", "generate")
    assert generated["status"] == "LOCAL_CHECKS_PASSED"
    if set(baseline["reviews"].values()) == {"promoted"}:
        assert generated["release_ready"] and not generated["release_blockers"]
    with zipfile.ZipFile(home / generated["archive"]) as docs:
        data = json.loads(docs.read("graphics-mind/acceptance.json"))
        assert data["migration"] == audit
        if "gpu_evidence" in data:
            assert data["gpu_evidence"] == json.loads((home / "evidence/acceptance/gpu-acceptance.json").read_bytes())
        assert data["historical_gkd"] == dataset("experiments", "reports/acceptance.json", "gkd")
        for group in ("knowledge", "engines"):
            assert sum(n.startswith(f"graphics-mind/{group}/") for n in docs.namelist()) == data["counts"][group]
    print("standalone report OK", data["counts"], flush=True)
    if "--gpu" in sys.argv:
        previous = data["gpu_evidence"]["runs"]
        fresh = run("benchmark", "run", "all", "--gpu")
        assert len(fresh["runs"]) == 5 and not fresh["failed"]
        assert fresh == json.loads((home / "reports/gpu-latest.json").read_bytes())
        pairs = []
        for old, new in zip(previous, fresh["runs"], strict=True):
            pair = run("benchmark", "compare", old["run_id"], new["run_id"], "--gpu")
            assert pair["metrics_equal"]
            pairs.append(pair)
        assert "条件不一致" in run("benchmark", "compare", previous[0]["run_id"], previous[1]["run_id"],
                                "--gpu", fail=True)["error"]
        assert run("workspace", "verify") == baseline
        print("standalone GPU OK", json.dumps(pairs), flush=True)
    scores = data["capability"]
    reference = json.loads((archive.parents[1] / "evidence/acceptance/capability.json").read_bytes())
    assert scores["version"] == baseline["version"]
    for key in ("inputs", "router_revision", "retrieval", "routing", "delta_assisted_minus_baseline"):
        assert scores[key] == reference[key], key
    print("standalone capability OK", scores["retrieval"], flush=True)
    with subprocess.Popen([sys.executable, "-B", "-E", "-s", "-m", "mind", "web", "--port", "0"],
                          cwd=home, stdout=subprocess.PIPE, encoding="utf8") as service:
        try:
            url = service.stdout.readline().strip().split()[-1]
            assert url.startswith("http://127.0.0.1:")
            with urlopen(url + "api/get?q=PCSS", timeout=10) as res:
                assert json.load(res) == run("knowledge", "get", "PCSS")
            with urlopen(url + "app.js", timeout=10) as res:
                assert res.read() == (home / "web/app.js").read_bytes()
            print("standalone Web and CLI parity OK", flush=True)
        finally:
            service.terminate()
    assert run("runtime", "build")["jobs"] == 127
    lab = run("lab", "run", "LAB-020")["runs"][0]
    comparison = run("lab", "compare", lab["run_id"])
    assert comparison["checks_equal"] and not comparison["changed_artifacts"] and not comparison["changed_metrics"]
    assert run("research", "run", "INNO-10")["runs"][0]["result_equal"]
    print("runtime 127 jobs, LAB-020 and INNO-10 OK", flush=True)
    command = ("pipeline", "run", "--only", "extension")
    assert run(*command)["passed"] == 3
    state = run("pipeline", "status")
    assert all(r["artifacts_equal"] and r["result_equal"] for r in state["tasks"]["extension"]["result"]["runs"])
    state["tasks"]["extension"]["status"] = "running"
    (home / ".local/pipeline.json").write_text(json.dumps(state), encoding="utf8")
    assert run(*command)["results"] == {"index": "skipped", "runtime": "skipped", "extension": "passed"}
    (home / ".local/cpu.zip").write_bytes(b"damaged")
    assert run(*command)["results"]["runtime"] == "passed"
    ext = home / "knowledge/datasets/implementations.jsonl"
    original = ext.read_bytes()
    dataset("implementations", "gkd/extension.py", "gkd", lambda text: text + "\n")
    promoted = "promoted" in baseline["reviews"].values()
    if not promoted:
        assert run(*command)["results"] == {"index": "skipped", "runtime": "passed", "extension": "passed"}
    stale = subprocess.run([sys.executable, "-B", "-m", "mind", "pipeline", "run", "--only", "evidence", "--json"],
                           cwd=home, capture_output=True, timeout=120)
    # Promoted domains check the runtime at index verification, before the evidence task.
    gate = "index" if promoted else "evidence"
    assert stale.returncode == 1 and "runtime refresh" in json.loads(stale.stdout)["errors"][gate]
    ext.write_bytes(original)
    print("pipeline resume, artifact recovery and changed inputs OK", flush=True)
    run("skill", "install", str(install.parent))
    assert run("doctor", skill=True)["version"] == baseline["version"]
    assert not list(install.rglob("capability_testset.json"))
    run("capability", "run", skill=True, fail=True)
    run("report", "generate", skill=True, fail=True)
    run("evolution", "rollback", "--actor", "test", skill=True, fail=True)
    answer = run("assist", "推荐移动端软阴影", skill=True)
    assert answer["intent"] == "select" and answer["device"] == "mobile" and answer["candidates"]
    assert run("assist", "液态玻璃", skill=True)["patterns"]
    assert run("knowledge", "get", "PCSS", skill=True)["experiments"]
    assert run("course", "status", "GAMES101", skill=True)["homeworks"][-1]["id"] == "GAMES101-Final"
    assert run("source", "verify", skill=True)["gkd"]["traceable_gku"] == 139
    assert "只读" in run("source", "verify", "--online", "--only", "books", skill=True, fail=True)["error"]
    assert run("audit", "coverage", skill=True)["coverage_pct"] == audit["coverage"]["coverage_pct"]
    assert run("decision", "audit", skill=True)["trace_sha256"] == audit["case_replay"]["trace_sha256"]
    assert run("diagnose", "--id", "FP-02", skill=True)["matched"] == 1
    assert run("algorithm", "search", "shadow", skill=True)["algorithms"]
    assert run("algorithm", "explain", "A14-PCSS", skill=True)["data"]["kind"] == "algorithm"
    assert run("visual", "analyze", "液态玻璃", skill=True)["data"]["id"] == "VE-06"
    assert run("shader", "search", "particle_update.wgsl", skill=True)["total"] == 1
    assert run("engine", "compare", "godot", "filament", skill=True)["common"] == ["A11-GGX", "A22-TAA"]
    assert run("research", "status", skill=True)["evidence_check"] == "snapshot"
    assert run("research", "plan", skill=True)["total"] == 10
    evidence = home / "knowledge/datasets/implementations.jsonl"
    original = evidence.read_bytes()
    dataset("implementations", "docs/test-report.txt", "gif", lambda text: text + " ")
    assert [r["record_id"] for r in run("research", "status")["needs_revalidation"]] == ["EVD-0086"]
    evidence.write_bytes(original)
    print("offline engineering and changed research evidence OK", flush=True)
    for engine in ("mage", "cocosairjs") if shutil.which("node") else ("mage",):
        ir = run("adapter", engine, "--task", "AT-02", "--memory-mb", "14", skill=True)
        assert ir["passes"] and ir["excluded"] and not ir["engine_executed"]
        print(engine, "OK")
    run("skill", "uninstall", str(install.parent))
    proposal = root / "experience.json"
    proposal.write_text(json.dumps(dict(kind="experience", title="Temporary test jaggies",
        verification=dict(type="experience", scope="cpu_reference"),
        proposed_by="test-author", content=dict(symptom="jaggies", fix="SSAA", gkus=["GKU-RASTER-0001"],
            scene="triangles", scope="CPU", reproduction="run LAB-01", exclusions="same camera", failure_conditions="motion"),
        source_ids=["SRC-GAMES101-HOME"], evidence=["reports/labs/lab-01.json"], rationale="isolated test")))
    cid = run("evolution", "propose", str(proposal))["id"]
    run("evolution", "validate", cid, "--regression-passed", "--regression-suite", "workspace")
    run("evolution", "review", cid, "--reviewer", "test-reviewer", "--approve", "--comment", "CPU fixture only")
    run("evolution", "promote", cid, "--actor", "test-editor")
    assert run("knowledge", "get", "EXP-015")["primary"]["data"]["title"] == "Temporary test jaggies"
    run("evolution", "rollback", "--actor", "test-editor")
    assert run("workspace", "verify") == baseline
    print("standalone evolution and rollback OK", flush=True)
    before = db.read_bytes()
    source = home / "knowledge/datasets/concepts.jsonl"
    source.write_bytes(source.read_bytes() + b" ")
    assert "交付文件已变化" in run("workspace", "verify", fail=True)["error"]
    assert db.read_bytes() == before
    print("offline Skill, change detection and index preservation OK", sha)
