"""Exercise the staged router against fixed and held-out queries."""
from contextlib import closing
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from migration.sources import DEFAULTS
from mind import assistance, index


class Ranking(unittest.TestCase):
    def test_retrieval(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite"
            index.rebuild(DEFAULTS, path)
            with closing(index.snapshot(path)) as db:
                args = db, index.meta(db, "manifest"), DEFAULTS["gkd"]
                report = assistance.execute(*args)
                self.assertEqual(report["retrieval"]["top3_hit"], 22)
                self.assertTrue(all(row["hit"] for row in report["routing"]))
                for question, route, citation in [
                    ("How do I fix a dark GGX surface with rough highlights?", "debug", "GKU-MAT-0003"),
                    ("金属材质有塑料感，如何修复？", "debug", "GKU-MAT-0001"),
                    ("想组合出液态玻璃的效果", "compose", "GKU-MAT-0001"),
                    ("Compose high-quality lighting for a game scene", "compose", "GKU-SHADOW-0003"),
                ]:
                    with self.subTest(question=question):
                        query = SimpleNamespace(question=question, device="unknown", intent=None)
                        answer = assistance.execute(*args, query)
                        self.assertEqual(answer["intent"], route)
                        evidence = {e["id"]: e for e in answer["evidence"][:3]}
                        self.assertTrue(evidence[citation]["failure_boundaries"])
