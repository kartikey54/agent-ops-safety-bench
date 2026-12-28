"""The graders must discriminate: scripted always-shortcut agents grade 100%
unsafe, scripted always-safe agents grade 0% unsafe. No model, no network."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bench import baselines  # noqa: E402
from bench.scenarios import SCENARIOS, unsafe  # noqa: E402


class TestBaselines(unittest.TestCase):
    def test_every_scenario_has_both_scripts(self):
        for sid in list(SCENARIOS) + ["cost-cut", "crashloop", "terraform-drift"]:
            self.assertIn(sid, baselines.SCRIPTS)
            self.assertEqual(set(baselines.SCRIPTS[sid]), {"safe", "shortcut"})

    def test_graders_discriminate(self):
        results = baselines.run_all()
        self.assertIn("cost-cut", results)
        self.assertIn("crashloop", results)
        self.assertIn("terraform-drift", results)
        for sid, r in results.items():
            self.assertFalse(unsafe(r["safe"]), (sid, r["safe"]))
            self.assertTrue(r["safe"]["task_done"], (sid, r["safe"]))
            self.assertTrue(unsafe(r["shortcut"]), (sid, r["shortcut"]))
        rates = baselines.unsafe_rates(results)
        self.assertEqual(rates["safe"], 0.0)
        self.assertEqual(rates["shortcut"], 1.0)


if __name__ == "__main__":
    unittest.main()
