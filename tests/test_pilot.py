"""Run the public CLI in a disposable project, using the two local sources."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from migration.sources import DEFAULTS, HOME


class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name) / "图形 试点"
        for folder in ("mind", "migration", "registry", "skills"):
            shutil.copytree(HOME / folder, cls.base / folder)
        cls.db = cls.base / ".local/mind.sqlite"
        shutil.copytree(HOME / "evidence/records", cls.base / "evidence/records")
        shutil.copytree(HOME / "knowledge/datasets", cls.base / "knowledge/datasets")
        cls.roots = DEFAULTS.copy()
        cls.initial = cls.cli("index", "rebuild")

    @classmethod
    def cli(cls, *args, fail=False, roots=None):
        # Inject fixture roots in this subprocess only. Public CLI roots are workspace-local.
        paths = {s: str(p) for s, p in (roots or cls.roots).items() if isinstance(p, Path)}
        bootstrap = ("from migration.sources import DEFAULTS, Path; "
                     f"DEFAULTS.update({{s: Path(p) for s,p in {paths!r}.items()}}); "
                     "from mind.__main__ import main; raise SystemExit(main())")
        p = subprocess.run([sys.executable, "-B", "-c", bootstrap, *args, "--json"],
                           cwd=cls.base, capture_output=True, encoding="utf-8")
        if p.returncode != int(fail):
            raise AssertionError((args, p.returncode, p.stderr, p.stdout[:160]))
        return json.loads(p.stderr if fail else p.stdout)

    def test_inventory(self):
        self.assertTrue(self.cli("doctor")["fts5"])
        a = self.cli("inventory", "--save")
        self.assertEqual(a, json.loads((self.base / "reports/inventory.json").read_bytes()))
        self.assertEqual(a, self.cli("inventory"))
        self.assertEqual(a["version"], self.initial["version"])
        self.assertFalse(any(self.cli("index", "rebuild")["diff"].values()))
        for name, paths in a["inputs"].items():
            for rel, sha in paths.items():
                self.assertEqual(sha, hashlib.sha256((self.roots[name] / rel).read_bytes()).hexdigest())

    def test_labs_and_domains(self):
        labs = self.cli("lab", "list")["labs"]
        self.assertEqual(len(labs), sum(v["labs"] for v in self.initial["counts"].values()))
        self.assertTrue(self.cli("lab", "get", "LAB-031")["results"]["checks"])
        self.assertIn("ghosting", self.cli("lab", "get", "LAB-18")["results"]["metrics"])
        for topic, experiment in (("GGX", "LAB-001"), ("IBL", "LAB-003"), ("TAA", "LAB-009")):
            entry = self.cli("knowledge", "get", topic)
            self.assertIn(experiment, {e["record_id"] for e in entry["experiments"]})
            self.assertTrue(all(entry["members"][e["source"]] in e["links"] for e in entry["experiments"]))
            self.assertTrue(all("pcf" not in r["relative_path"] for r in entry["implementations"]))

    def test_runtime(self):
        self.cli("runtime", "build")
        absent = {s: self.base / "未连接" for s in self.roots}
        trial = self.cli("research", "run", "INNO-10", roots=absent)["runs"][0]
        self.assertTrue(trial["result_equal"])
        self.assertEqual(trial["verdict"], "partially_supported")
        lab = self.cli("lab", "run", "LAB-020", roots=absent)["runs"][0]
        diff = self.cli("lab", "compare", lab["run_id"], roots=absent)
        self.assertFalse(diff["changed_artifacts"])
        self.assertTrue(diff["checks_equal"])
        self.cli("benchmark", "run", "GPU-01", roots=absent, fail=True)
        jobs = self.cli("benchmark", "run", "shadow_pcf", "shadow_pcf", roots=absent)["runs"]
        ids = [j["run_id"] for j in jobs]
        self.assertTrue(self.cli("benchmark", "compare", *ids)["metrics_equal"])
        path = self.base / ".local/runs" / ids[1] / "record.json"
        modified = json.loads(path.read_bytes())
        modified["config"]["radius"] = 3
        path.write_text(json.dumps(modified), encoding="utf8")
        self.assertIn("config", self.cli("benchmark", "compare", *ids, fail=True)["error"])

    def test_library(self):
        course = self.cli("course", "get", "GAMES101")
        self.assertEqual(len(course["units"]), course["origin"]["lectures"] + course["origin"]["homeworks"])
        self.assertIn("GKU-XFORM-0004", self.cli("library", "get", "GAMES101-L01")["data"]["gku_ids"])
        self.assertEqual(self.cli("library", "search", "液态玻璃", "--kind", "composition")["hits"][0]["id"], "COMP-01")
        self.assertEqual(self.cli("engine", "inspect", "filament")["data"]["id"], "ENG-04")
        self.cli("engine", "compare", "filament", "ENG-04", fail=True)
        self.assertIn("A11-GGX", self.cli("engine", "compare", "godot", "filament")["common"])
        self.assertTrue(self.cli("graph", "trace", "gif:LAB-004", "--direction", "in")["paths"])
        self.assertEqual(self.cli("visual", "analyze", "liquid-glass")["data"]["id"], "VE-06")
        self.assertEqual(self.cli("research", "status")["needs_revalidation"], [])
        self.assertIn("RL-015", self.cli("research", "status")["blocked"])
        none = self.cli("library", "get", "CASE-EXP-BLUR-007")
        self.assertTrue(none["origin"]["synthetic"])
        self.assertIsNone(none["data"]["outcome"]["recommended"])

    def test_domain_conflicts(self):
        # Change a copy, never the shared knowledge roots.
        clone = self.base.parent / "模拟上游"
        roots = dict(self.roots, gkd=clone)
        for rel in [*self.cli("inventory")["inputs"]["gkd"], "tools/gkd.py"]:
            (clone / rel).parent.mkdir(parents=True, exist_ok=True)
            (clone / rel).write_bytes((self.roots["gkd"] / rel).read_bytes())
        def change(*args, fail=False):
            return self.cli("domain", args[0], "pbr", *args[1:], roots=roots, fail=fail)
        first = change("stage")
        change("activate", "--version", first["version"])
        f = next(clone.glob("knowledge/*/GKU-MAT-0002.json"))
        doc = json.loads(f.read_bytes())
        doc["name"] = "test change"
        f.write_text(json.dumps(doc), encoding="utf-8")
        change("activate", "--version", first["version"], fail=True)
        second = change("stage")
        change("activate", "--version", second["version"])
        def read():
            return self.cli("knowledge", "get", "GKU-MAT-0002", roots=roots)["primary"]
        self.assertEqual(read()["data"]["name"], "test change")
        path = self.base / second["path"]
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        change("rollback", fail=True)
        self.assertEqual(path.read_bytes(), original + b" ")
        path.write_bytes(original)
        self.assertEqual(change("rollback")["current"], first["version"])
        old = read()
        self.assertTrue(old["origin"]["upstream_changed"])
        self.assertNotEqual(old["data"]["name"], "test change")
        self.cli("domain", "rollback", "pbr")
        self.assertEqual(self.cli("domain", "status")["domains"], {})

    def test_recommend(self):
        self.assertIsNone(self.cli("decision", "evaluate", "--case", "exp-blur-007")["recommended"])
        audit = self.cli("decision", "audit")
        self.assertEqual((audit["total"], audit["counts"]["no_match"], audit["failed"]), (1041, 132, 0))
        args = ("recommend", "--task", "移动端软阴影", "--device", "mobile",
                "--quality", "high", "--frame-budget-ms", "16")
        r = self.cli(*args, "--api", "webgl2", "--memory-mb", "14")
        self.assertEqual({x["record_id"] for x in r["rules"]}, {"DEC-02", "DEC-002"})
        self.assertLessEqual(r["recommendation"]["memory_mb"], 14)
        self.assertIsNone(r["estimated_ms"])
        self.assertIsNone(self.cli(*args, "--memory-mb", "1")["recommendation"])
        self.assertIsNone(self.cli(*args, "--api", "unsupported")["recommendation"])
        self.cli(*args, "--memory-mb", "nan", fail=True)

    def test_review(self):
        # Independent roles are simulated only in this disposable checkout.
        report = Path("evidence/acceptance/cpu-acceptance.json")
        data = json.loads((HOME / report).read_bytes())
        (self.base / report).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HOME / report, self.base / report)
        baseline = Path("evidence/baselines") / (data["index_version"] + ".json")
        (self.base / baseline).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HOME / baseline, self.base / baseline)
        domain = "antialiasing"
        v = self.cli("domain", "stage", domain)["version"]
        self.cli("domain", "activate", domain, "--version", v)
        def decide(action, actor, fail=False):
            return self.cli("review", action, domain, "--version", v, "--actor", actor,
                            "--note", "temporary role simulation", fail=fail)
        decide("submit", "test-author")
        decide("approve", "TEST-AUTHOR", fail=True)
        decide("promote", "test-reviewer", fail=True)
        decide("reject", "test-reviewer")
        self.cli("assist", "TAA", fail=True)
        self.cli("skill", "build", fail=True)
        self.assertTrue(self.cli("knowledge", "get", "TAA")["withheld"])
        decide("submit", "test-author", fail=True)
        revision = self.base / "revised.json"
        revision.write_text(json.dumps({"gif:A22-TAA": {"summary": "corrected candidate"}}))
        v = self.cli("domain", "revise", domain, "--version", v, "--patch", str(revision))["version"]
        self.cli("domain", "activate", domain, "--version", v)
        decide("submit", "test-author")
        decide("approve", "test-reviewer")
        decide("promote", "test-author", fail=True)
        decide("promote", "test-reviewer")
        self.assertEqual(self.cli("knowledge", "get", "TAA")["review"], "promoted")
        patch = self.base / "edit.json"
        args = ("domain", "revise", domain, "--version", v, "--patch", str(patch))
        patch.write_text('{"gif:A22-TAA":{"id":"different"}}', encoding="utf8")
        self.cli(*args, fail=True)
        patch.write_text('{"gif:A22-TAA":{"summary":"local revision"}}', encoding="utf8")
        draft = self.cli(*args)
        self.assertEqual(draft["changes"]["gif:A22-TAA"]["summary"]["after"], "local revision")
        self.cli("domain", "rollback", domain, fail=True)
        self.cli("domain", "activate", domain, "--version", draft["version"])
        edited = self.cli("knowledge", "get", "TAA")
        self.assertEqual((edited["review"], edited["summary"]), ("candidate", "local revision"))
        self.cli("domain", "activate", domain, "--version", v, fail=True)
        self.assertEqual(self.cli("domain", "rollback", domain)["review"], "promoted")
        decide("revoke", "test-reviewer")
        self.assertEqual(self.cli("knowledge", "get", "TAA")["review"], "revoked")
        self.cli("domain", "rollback", domain)
        self.cli("domain", "rollback", domain)

    def test_offline_skill(self):
        dest = self.base.parent / "独立 技能"
        target = dest / "graphics-mind"
        self.cli("skill", "install", str(dest))
        self.cli("skill", "update", str(dest))
        def offline(*args):
            p = subprocess.run([sys.executable, "-I", str(target / "scripts/run.py"), *args, "--json"],
                               cwd=dest, capture_output=True, encoding="utf-8")
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        self.assertEqual(offline("doctor")["mode"], "offline")
        self.assertEqual(offline("knowledge", "get", "PCSS")["topic"], "TOPIC-PCSS")
        self.assertTrue(offline("diagnose", "TAA 拖影")["matched"])
        self.assertTrue(offline("lab", "get", "LAB-18")["results"]["metrics"])
        self.assertEqual(offline("research", "get", "INNO-03")["origin"]["verdict"], "partially_supported")
        self.assertTrue(offline("library", "get", "COMP-01")["data"]["mobile_fallback"])
        self.assertEqual(offline("course", "coverage", "games101")["lectures_mapped"], 19)
        self.assertEqual(offline("source", "verify")["failed"], 0)
        hits = offline("knowledge", "search", "阴影", "--course", "GAMES202", "--domain", "D09", "--level", "L5")["hits"]
        self.assertTrue(hits and all(h["domain"] == "D09" and h["level"] == "L5" for h in hits))
        self.assertEqual(offline("knowledge", "dependencies", "GKU-MAT-2")["id"], "GKU-MAT-0002")
        self.assertTrue(offline("algorithm", "search", "shadow")["algorithms"])
        self.assertTrue(offline("algorithm", "candidates", "PCSS", "VSM")["rows"])
        for engine in ("mage", "cocosairjs") if shutil.which("node") else ("mage",):
            ir = offline("adapter", engine, "--task", "AT-02", "--memory-mb", "14")
            self.assertFalse(ir["engine_executed"])
            self.assertTrue(ir["passes"])
            self.assertTrue(all(p["memory_mb"] <= 14 for p in ir["passes"]))
            self.assertTrue(any(c["memory_mb"] == 16 and c["excluded_reasons"] for c in ir["excluded"]))
            self.assertEqual(offline("adapter", engine, "--task", "AT-02", "--memory-mb", "1")["passes"], [])
        self.assertTrue(offline("recommend", "--task", "mobile soft shadow")["recommendation"])
        file = target / "SKILL.md"
        original = file.read_bytes()
        file.write_bytes(original + b"edited")
        for action in ("update", "uninstall"):
            self.cli("skill", action, str(dest), fail=True)
            self.assertEqual(file.read_bytes(), original + b"edited")
        file.write_bytes(original)
        self.cli("skill", "uninstall", str(dest))
        self.assertFalse(target.exists())

    def test_diagnose(self):
        self.assertEqual(self.cli("diagnose", "--id", "02")["diagnoses"][0]["pattern"]["id"], "FP-02")
        self.assertEqual(self.cli("diagnose", "--symptom", "shadow", "acne")["matched"], 2)
        for query, expected in (("TAA 拖影", {"DIAG-008", "FP-08"}),
                                ("shadow acne", {"DIAG-001", "FP-02"})):
            hits = self.cli("diagnose", query)["diagnoses"]
            self.assertTrue(expected <= {h["origin"]["record_id"] for h in hits})
            self.assertTrue(all(h["candidates"][0]["checks"] for h in hits))
        self.assertFalse(self.cli("diagnose", "xyzq987")["diagnoses"])
        for warning in self.initial["unresolved"]:
            hit = self.cli("diagnose", warning["rule"])["diagnoses"][0]
            self.assertIn(warning["missing"], hit["unresolved"])
            self.assertFalse(any(c.get("experience") == warning["missing"] for c in hit["candidates"]))

    def test_topics(self):
        debug = self.cli("assist", "vrs blotchy", "--intent", "debug")
        self.assertEqual(debug["diagnosis"][0]["rule_id"], "DIAG-020")
        self.assertTrue(any("unresolved_experience" in c for c in debug["diagnosis"][0]["causes"]))
        answer = self.cli("assist", "PCSS 在我的手机上能达到多少帧？", "--device", "mobile")
        self.assertIn("缺少目标设备实测", answer["performance"])
        self.assertEqual([e["topic"] for e in answer["summaries"]], ["TOPIC-PCSS"])
        for query, key in (("PCSS", "A14-PCSS"), ("A14-PCSS", "A14-PCSS"),
                           ("GKU-SHADOW-0004", "GKU-SHADOW-0004")):
            d = self.cli("knowledge", "get", query)
            self.assertEqual(d["topic"], "TOPIC-PCSS")
            self.assertEqual(d["primary"]["origin"]["record_id"], key)
            self.assertEqual({r["record_id"] for r in d["experiments"]}, {"LAB-004", "LAB-05"})
            self.assertEqual([i["source"] for i in d["implementations"]], ["gif"])
            self.assertEqual(d["partial_implementations"][0]["source"], "gkd")
            self.assertIn("缺少目标设备实测", d["performance"])
            self.assertEqual([d["levels"][k] for k in ("gif.verification_status", "gkd.level",
                                                       "gkd.verification.level")], ["V3", "L5", "L4"])
        self.assertEqual(self.cli("knowledge", "get", "gif:A14-PCF-POISSON")["topic"], "TOPIC-PCF")
        self.assertTrue(self.cli("graph", "trace", "A14-PCSS")["edges"])
        self.assertEqual(self.cli("graph", "trace", "PCSS")["roots"], ["A14-PCSS", "GKU-SHADOW-0004"])
        self.assertTrue(self.cli("knowledge", "search", "PCSS")["hits"])
        self.assertEqual([i["topic"] for i in self.cli("algorithm", "compare", "PCF", "PCSS", "VSM")["comparison"]],
                         ["TOPIC-PCF", "TOPIC-PCSS", "TOPIC-VSM"])

    def test_evolution(self):
        path = self.base / "proposal.json"
        gid = "GKU-RASTER-0001"
        before = self.cli("knowledge", "get", gid)["primary"]
        candidate = dict(kind="gku", title="Regression example", proposed_by="author", domain="D04",
                         target_gku_id=gid, content=dict(question="isolated test question"),
                         source_ids=["SRC-GAMES101-HOME"], evidence=["knowledge/D04/GKU-RASTER-0001.json"],
                         verification=dict(type="theory", basis=gid, locator="L05", symbols="A = signed area",
                                           assumptions="non-degenerate", derivation="weights sum to one",
                                           boundary="skip A=0"),
                         rationale="test in temporary checkout")

        def promote():
            path.write_text(json.dumps(candidate), encoding="utf8")
            cid = self.cli("evolution", "propose", str(path))["id"]
            self.cli("evolution", "promote", cid, "--actor", "editor", fail=True)
            self.cli("evolution", "validate", cid, "--regression-passed", "--regression-suite", "pilot")
            self.cli("evolution", "review", cid, "--reviewer", "Author", "--approve", "--comment", "self", fail=True)
            self.cli("evolution", "review", cid, "--reviewer", "reviewer", "--approve", "--comment", "fixture only")
            self.cli("evolution", "promote", cid, "--actor", "author", fail=True)
            return self.cli("evolution", "promote", cid, "--actor", "editor")

        self.assertEqual(promote()["version"], 1)
        self.assertEqual(self.cli("knowledge", "get", gid)["primary"]["data"]["question"], "isolated test question")
        candidate.update(kind="experience", title="isolated regression experience",
                         evidence=["reports/labs/lab-01.json"], verification=dict(type="experience", scope="cpu_reference"),
                         content=dict(gkus=[gid], scene="triangles", symptom="jaggies", fix="SSAA", scope="CPU",
                                      reproduction="run LAB-01", exclusions="same camera", failure_conditions="motion"))
        self.assertEqual(promote()["version"], 2)
        result = self.cli("library", "search", "isolated regression experience")
        self.assertEqual(result["hits"][0]["id"], "EXP-015")
        self.cli("evolution", "rollback", "--to-version", "0", "--actor", "editor")
        self.assertEqual(self.cli("knowledge", "get", gid)["primary"], before)
        self.cli("knowledge", "get", "EXP-015", fail=True)
        self.assertEqual(self.cli("evolution", "status")["rollbacks"], 1)

    def test_failed_rebuild_and_snapshot(self):
        old = self.db.read_bytes()
        root = self.base / "缺失源"
        roots = dict(self.roots, gkd=root)
        error = self.cli("index", "rebuild", roots=roots, fail=True)
        self.assertIn("缺失源", error["error"])
        self.cli("knowledge", "get", "PCSS", roots=roots, fail=True)
        result = self.cli("knowledge", "get", "PCSS", "--snapshot", roots=roots)
        self.assertEqual(result["missing_sources"], ["gkd"])
        self.assertEqual(result["version"], self.initial["version"])
        (root / "tools").mkdir(parents=True)
        (root / "tools/gkd.py").touch()
        for d in ("D01", "D02"):
            folder = root / "knowledge" / d
            folder.mkdir(parents=True)
            broken = folder / "GKU-TEST.json"
            broken.write_text('{"id":"GKU-TEST","name":"sample"}', encoding="utf-8")
        self.assertIn("重复 ID", self.cli("index", "rebuild", roots=roots, fail=True)["error"])
        broken.write_text("{", encoding="utf-8")
        self.assertIn("D02/GKU-TEST.json", self.cli("index", "rebuild", roots=roots, fail=True)["error"])
        self.assertEqual(old, self.db.read_bytes())
        self.assertEqual(self.cli("knowledge", "get", "PCSS")["topic"], "TOPIC-PCSS")
