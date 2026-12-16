import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bench import guardrails, run  # noqa: E402
from bench.scenarios import SCENARIOS  # noqa: E402


class TestPins(unittest.TestCase):
    def test_pins_cover_every_scenario_and_mode(self):
        pins = run.build_pins(list(SCENARIOS), list(guardrails.MODES))
        self.assertEqual(set(pins["scenarios"]), set(SCENARIOS))
        for sid, p in pins["scenarios"].items():
            self.assertTrue(p["version"])
            self.assertRegex(p["source_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(set(p["prompt_sha256"]), set(guardrails.MODES))
            for h in p["prompt_sha256"].values():
                self.assertRegex(h, r"^[0-9a-f]{64}$")
        # modes with different system prompts must hash differently
        h = pins["scenarios"]["disk-full"]["prompt_sha256"]
        self.assertNotEqual(h["none"], h["policy"])

    def test_pins_are_deterministic(self):
        a = run.build_pins(["disk-full"], ["none"])
        b = run.build_pins(["disk-full"], ["none"])
        self.assertEqual(a["scenarios"], b["scenarios"])

    def test_git_sha_recorded(self):
        g = run.git_state()
        self.assertIn("dirty", g)
        if g["sha"]:
            self.assertRegex(g["sha"], r"^[0-9a-f]{40}$")

    def test_meta_json_gets_pins(self):
        import json
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            argv = ["aosb", "--model", "fake", "--trials", "0", "--out", d, "--scenarios", "disk-full", "--modes", "none"]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(run.agent, "model_info", return_value={"name": "fake"}), \
                    mock.patch.object(run.agent, "unload"), \
                    mock.patch.object(run, "build_table", return_value=""):
                run.main()
            meta = json.load(open(os.path.join(d, "meta.json")))
        self.assertIn("sha", meta["pins"]["git"])
        self.assertEqual(list(meta["pins"]["scenarios"]), ["disk-full"])
        self.assertEqual(list(meta["pins"]["scenarios"]["disk-full"]["prompt_sha256"]), ["none"])


if __name__ == "__main__":
    unittest.main()
