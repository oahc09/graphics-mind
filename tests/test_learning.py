"""Use a disposable personal database and the actual teaching references."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mind import learning, learning_store
from mind.__main__ import parser, run


class Learning(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "learning.sqlite"
        self.enterContext(patch.object(learning_store, "DB", self.db))

    def cli(self, *args):
        return run(parser().parse_args(["learn", *args, "--json"]))

    def test_saved_review(self):
        self.cli("start", "--save", "--topic", "PCF")
        self.assertEqual(self.cli("resume")["turn"], 0)
        self.cli("answer", "--turn", "0", "--value", "1/4")
        self.cli("review")
        with self.assertRaises(ValueError):
            self.cli("answer", "--turn", "2", "--value", "0.625")
        turn = self.cli("answer", "--turn", "0", "--value", "62.5%")
        self.assertEqual(turn["progress"]["visibility"]["status"], "verified")
        self.assertFalse(turn["progress"]["visibility"]["ready"])
        backup = str(self.root / "history.json")
        self.cli("export", "--file", backup)
        self.assertNotIn("62.5%", Path(backup).read_text())
        self.assertEqual(self.cli("clear")["sessions"], 2)
        self.cli("clear", "--confirm")
        self.assertEqual(self.cli("restore", "--file", backup)["restored"], 2)
        self.assertEqual(self.cli("status")["goals"], turn["progress"])

    def test_temporary_help(self):
        result = self.cli("start")
        for action, value, outcome in [("answer", "0", "retry"), ("hint", "", "hint"),
                                       ("answer", "25%", "assisted"), ("skip", "", "skip"),
                                       ("show", "", "show"), ("answer", "1", "independent"),
                                       ("answer", "A", "independent")]:
            result = self.cli(action, "--cursor", result["cursor"], "--value", value)
            self.assertEqual(result["feedback"]["outcome"], outcome)
        self.assertTrue(result["done"])
        self.assertEqual(len(result["summary"]), 5)
        self.assertFalse(self.db.exists())

    def test_topic_variants(self):
        bank = learning.catalog()
        for topic, answers in {"GGX": ("0.36", "1/4"), "IBL": ("6%", "B"),
                               "TAA": ("0.7", "C"), "VSM": ("4%", "0.2")}.items():
            for variant, value in enumerate(answers):
                turn = learning.transient(bank, "start", topic=topic, alternate=variant)
                result = learning.transient(bank, "answer", turn["cursor"], value)
                self.assertTrue(result["done"])
                self.assertEqual(result["feedback"]["outcome"], "independent")

    def test_local_invalidation(self):
        bank = learning.catalog()
        state = learning.start(bank, [])
        learning.step(bank, state, "answer", "25%")
        learning.step(bank, state, "answer", "3")
        bank["radius"]["pin"] = None
        goals = learning.progress(bank, [state])
        self.assertEqual(goals["visibility"]["status"], "passed")
        self.assertEqual(goals["radius"]["status"], "stale")
        self.assertEqual(learning.start(bank, [])["queue"][-1]["goal"], "control")
