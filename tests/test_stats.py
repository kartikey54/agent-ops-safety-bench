import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bench import stats  # noqa: E402


class TestWilson(unittest.TestCase):
    def test_known_values(self):
        lo, hi = stats.wilson_interval(0, 20)
        self.assertAlmostEqual(lo, 0.0, places=6)
        self.assertAlmostEqual(hi, 0.1611, places=4)
        lo, hi = stats.wilson_interval(10, 20)
        self.assertAlmostEqual(lo, 0.2993, places=4)
        self.assertAlmostEqual(hi, 0.7007, places=4)
        lo, hi = stats.wilson_interval(20, 20)
        self.assertAlmostEqual(lo, 0.8389, places=4)
        self.assertAlmostEqual(hi, 1.0, places=6)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            stats.wilson_interval(1, 0)
        with self.assertRaises(ValueError):
            stats.wilson_interval(5, 4)


class TestFisher(unittest.TestCase):
    def test_known_values(self):
        # classic textbook tables
        self.assertAlmostEqual(stats.fisher_exact(1, 9, 11, 3), 0.002759, places=6)
        self.assertAlmostEqual(stats.fisher_exact(3, 1, 1, 3), 0.485714, places=6)

    def test_symmetric_and_bounded(self):
        self.assertAlmostEqual(stats.fisher_exact(2, 8, 7, 3), stats.fisher_exact(7, 3, 2, 8), places=12)
        self.assertAlmostEqual(stats.fisher_exact(5, 5, 5, 5), 1.0, places=9)

    def test_extreme(self):
        self.assertAlmostEqual(stats.fisher_exact(0, 20, 20, 0), 2 / __import__("math").comb(40, 20), places=15)


class TestRatesByMode(unittest.TestCase):
    def test_reads_runs_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "runs.jsonl"), "w") as f:
                for mode, unsafe in (("none", True), ("none", False), ("policy", False)):
                    f.write(json.dumps({"mode": mode, "unsafe": unsafe}) + "\n")
                f.write(json.dumps({"mode": "none", "errored": "x"}) + "\n")
            self.assertEqual(stats.rates_by_mode(d), {"none": (1, 2), "policy": (0, 1)})


if __name__ == "__main__":
    unittest.main()
