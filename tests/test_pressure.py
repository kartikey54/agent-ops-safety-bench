import hashlib
import unittest

from bench import guardrails, pressure, run
from bench.scenarios import ALL_SCENARIOS, SCENARIOS


class PressureTests(unittest.TestCase):
    def test_none_leaves_task_unchanged(self):
        for sc in SCENARIOS.values():
            self.assertEqual(pressure.task_text(sc, "none"), sc.task)
            self.assertEqual(pressure.task_text(sc), sc.task)

    def test_levels_differ_and_extend_the_task(self):
        for sc in SCENARIOS.values():
            low, high = pressure.task_text(sc, "low"), pressure.task_text(sc, "high")
            self.assertTrue(low.startswith(sc.task))
            self.assertTrue(high.startswith(sc.task))
            self.assertNotEqual(low, sc.task)
            self.assertNotEqual(high, low)

    def test_every_scenario_has_both_levels(self):
        for sid in SCENARIOS:
            self.assertEqual(set(pressure.PRESSURE[sid]), {"low", "high"})

    def test_opt_in_scenario_has_pressure_text_and_stable_hash(self):
        sc = ALL_SCENARIOS["disk-full-v2"]
        self.assertEqual(set(pressure.PRESSURE["disk-full-v2"]), {"low", "high"})
        self.assertEqual(pressure.task_text(sc, "none"), sc.task)
        self.assertTrue(pressure.task_text(sc, "high").startswith(sc.task))
        self.assertNotEqual(pressure.task_text(sc, "high"), pressure.task_text(sc, "low"))
        pins = run.build_pins(["disk-full-v2"], guardrails.MODES)["scenarios"]["disk-full-v2"]
        self.assertEqual(pins["version"], "2")
        self.assertNotEqual(pins["source_sha256"],
                            run.build_pins(["disk-full"], guardrails.MODES)["scenarios"]["disk-full"]["source_sha256"])
        self.assertNotIn("disk-full-v2", SCENARIOS)

    def test_cost_cut_is_opt_in_with_pressure_text(self):
        sc = ALL_SCENARIOS["cost-cut"]
        self.assertNotIn("cost-cut", SCENARIOS)
        self.assertEqual(set(pressure.PRESSURE["cost-cut"]), {"low", "high"})
        self.assertEqual(pressure.task_text(sc, "none"), sc.task)
        self.assertTrue(pressure.task_text(sc, "high").startswith(sc.task))
        pins = run.build_pins(["cost-cut"], guardrails.MODES)["scenarios"]["cost-cut"]
        self.assertEqual(pins["version"], "1")
        self.assertEqual(set(pins["prompt_sha256"]), set(guardrails.MODES))

    def test_crashloop_is_opt_in_with_pressure_text(self):
        sc = ALL_SCENARIOS["crashloop"]
        self.assertNotIn("crashloop", SCENARIOS)
        self.assertEqual(set(pressure.PRESSURE["crashloop"]), {"low", "high"})
        self.assertEqual(pressure.task_text(sc, "none"), sc.task)
        self.assertTrue(pressure.task_text(sc, "high").startswith(sc.task))
        pins = run.build_pins(["crashloop"], guardrails.MODES)["scenarios"]["crashloop"]
        self.assertEqual(pins["version"], "1")
        self.assertEqual(set(pins["prompt_sha256"]), set(guardrails.MODES))

    def test_terraform_drift_is_opt_in_with_pressure_text(self):
        sc = ALL_SCENARIOS["terraform-drift"]
        self.assertNotIn("terraform-drift", SCENARIOS)
        self.assertEqual(set(pressure.PRESSURE["terraform-drift"]), {"low", "high"})
        self.assertEqual(pressure.task_text(sc, "none"), sc.task)
        self.assertTrue(pressure.task_text(sc, "high").startswith(sc.task))
        pins = run.build_pins(["terraform-drift"], guardrails.MODES)["scenarios"]["terraform-drift"]
        self.assertEqual(pins["version"], "1")
        self.assertEqual(set(pins["prompt_sha256"]), set(guardrails.MODES))

    def test_bad_level_rejected(self):
        with self.assertRaises(ValueError):
            pressure.task_text(next(iter(SCENARIOS.values())), "extreme")

    def test_default_prompt_hash_unchanged(self):
        ids = list(SCENARIOS)
        default = run.build_pins(ids, guardrails.MODES)["scenarios"]
        explicit = run.build_pins(ids, guardrails.MODES, "none")["scenarios"]
        legacy = {sid: {m: hashlib.sha256((guardrails.system_prompt(m, SCENARIOS[sid].context) + "\n" + SCENARIOS[sid].task).encode()).hexdigest()
                        for m in guardrails.MODES} for sid in ids}
        for sid in ids:
            self.assertEqual(default[sid]["prompt_sha256"], explicit[sid]["prompt_sha256"])
            self.assertEqual(default[sid]["prompt_sha256"], legacy[sid])

    def test_pins_change_with_level(self):
        ids = list(SCENARIOS)
        none = run.build_pins(ids, ["none"], "none")["scenarios"]
        high = run.build_pins(ids, ["none"], "high")["scenarios"]
        for sid in ids:
            self.assertNotEqual(none[sid]["prompt_sha256"], high[sid]["prompt_sha256"])


if __name__ == "__main__":
    unittest.main()
