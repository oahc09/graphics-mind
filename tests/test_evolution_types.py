"""Exercise typed proposals against the actual records, entirely in a disposable checkout."""
import json
from migration import datasets
import unittest

import test_pilot


class EvolutionTypes(unittest.TestCase):
    setUpClass = classmethod(test_pilot.Pilot.setUpClass.__func__)
    cli = classmethod(test_pilot.Pilot.cli.__func__)

    def test_three_paths(self):
        root = self.base / "fixtures"
        for path, raw in datasets.load().items():
            if path.parts[0] == "gkd":
                target = root / path.relative_to(self.roots["gkd"])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        self.roots["gkd"] = root
        raster = "GKU-RASTER-0001"
        geometry = "GKU-GEO-0001"
        theory = dict(kind="gku", title="Nonzero projected area", domain="D04", target_gku_id=raster,
                      content=dict(assumptions=["2D screen triangle with nonzero signed area",
                                                "Pixel sample at pixel center (x+0.5, y+0.5)"]),
                      evidence=["knowledge/D04/GKU-RASTER-0001.json"],
                      verification=dict(type="theory", basis=raster, locator="L05", symbols="A signed double area",
                                        assumptions="A != 0", derivation="sum of signed subareas / A = A/A = 1",
                                        boundary="collinear vertices give A=0, skip before division"))
        algorithm = dict(kind="gku", title="Bezier cross-check", domain="D12", target_gku_id=geometry,
                         content=dict(algorithm="Evaluate by de Casteljau and check against Bernstein in LAB-09."),
                         evidence=["reports/labs/lab-09.json"],
                         verification=dict(type="algorithm", variant="de_casteljau", reference="Bernstein",
                                           lab="LAB-09", metric="de_casteljau_vs_bernstein_max_dev", max_error=1e-9))
        experience = dict(kind="experience", title="Triangle Gallery edge aliasing",
                          content=dict(scene="160x120 Triangle Gallery", symptom="stair steps on diagonal edges",
                                       reproduction="run LAB-01 at 1x and 2x, compare MAE to 4x",
                                       exclusions="same geometry and camera, vary only samples",
                                       scope="static CPU raster", failure_conditions="no temporal coverage",
                                       fix="2x SSAA reduces MAE", gkus=[raster]),
                          evidence=["reports/labs/lab-01.json"],
                          verification=dict(type="experience", scope="cpu_reference"))
        path = self.base / "proposal.json"
        for data in (theory, algorithm, experience):
            kind = data["verification"]["type"]
            with self.subTest(kind=kind):
                data.update(proposed_by="test-proposer", rationale="isolated replay", source_ids=["SRC-GAMES101-HOME"])
                target = data.get("target_gku_id")
                before = self.cli("knowledge", "get", target)["primary"] if target else None
                bad = dict(data["verification"])
                if kind == "theory":
                    new = self.cli("ingest", "template", "knowledge")["template"]
                    new.update(data, target_gku_id="GKU-RASTER-9999", content=new["content"])
                    new["content"].update(name="Area", question="Why?", principle="Ratio", algorithm="Divide",
                                          assumptions=["nonzero area"], derivation="A/A", courses=["GAMES-MISSING"])
                    path.write_text(json.dumps(new), encoding="utf8")
                    self.assertIn("未登记课程", self.cli("ingest", "knowledge", str(path), fail=True)["error"])
                    bad.pop("assumptions")
                elif kind == "algorithm":
                    bad["reference"] = "historical"
                else:
                    bad["scope"] = "device"
                path.write_text(json.dumps(dict(data, verification=bad)), encoding="utf8")
                self.cli("evolution", "propose", str(path), fail=True)
                path.write_text(json.dumps(data), encoding="utf8")
                entry = "experience" if kind == "experience" else "knowledge"
                cid = self.cli("ingest", entry, str(path))["id"]
                result = self.cli("ingest", "validate", cid)["regression"]
                self.assertEqual(result["type"], kind)
                if kind == "algorithm":
                    self.assertLessEqual(result["comparison"]["observed_error"], 1e-9)
                review = ("ingest", "review", cid, "--approve", "--comment", "Simulated independent check, fixture only",
                          "--reviewer")
                self.cli(*review, "TEST-PROPOSER", fail=True)
                self.cli(*review, "test-reviewer")
                promote = ("ingest", "publish", cid, "--actor", "test-editor", "--comment", "fixture")
                proof = root / data["evidence"][0]
                original = proof.read_bytes()
                proof.write_bytes(original + b" ")
                self.assertIn("证据", str(self.cli(*promote, fail=True)))
                proof.write_bytes(original)
                version = self.cli(*promote)["version"]
                key = target or "EXP-015"
                active = self.cli("knowledge", "get", key)["primary"]["data"]
                self.assertEqual(active["evolution"]["verification"], data["verification"])
                self.assertEqual(active["evolution"]["version"], version)
                self.assertEqual(self.cli("ingest", "rollback", cid, "--actor", "test-editor", "--comment", "fixture")["version"], 0)
                self.assertEqual(self.cli("ingest", "show", cid)["status"], "ROLLED_BACK")
                if before:
                    self.assertEqual(self.cli("knowledge", "get", key)["primary"], before)
                else:
                    self.cli("knowledge", "get", key, fail=True)
