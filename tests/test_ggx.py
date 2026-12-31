from unittest import TestCase, mock

from mind import ggx


class GGX(TestCase):
    def test_independent_controls(self):
        report = ggx.verify()
        self.assertEqual(len(report["cases"]), 5)
        self.assertLessEqual(max(row["error"] for row in report["cases"]), 0.001)

    def test_legacy_rejected(self):
        with mock.patch.object(ggx, "estimate", side_effect=lambda r, nv: ggx.LEGACY[r]):
            with self.assertRaisesRegex(ValueError, "超出容差"):
                ggx.verify()
