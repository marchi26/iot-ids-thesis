"""Guard the approved RF scope without training a model."""
import unittest

from run_rf_robustness import PILOT, SEEDS, model_for_seed, plan, read_json


class RobustnessScopeTests(unittest.TestCase):
    def test_exact_plan(self):
        fits = plan()
        self.assertEqual(len(fits), 56)
        self.assertEqual(len(set(fits)), 56)
        self.assertEqual(SEEDS, (1601, 1607, 1609, 1613))
        for seed in SEEDS:
            self.assertEqual(sum(s == seed and phase == "refit" for s, phase, _ in fits), 7)
            self.assertEqual(sum(s == seed and phase == "diagnostic" for s, phase, _ in fits), 7)
        self.assertTrue(all(config.startswith("fixed_") for _, _, config in fits))

    def test_only_random_state_changes(self):
        pilot = read_json(PILOT / "manifest.json")
        original = pilot["models"]["random_forest"]
        for seed in SEEDS:
            params = model_for_seed(seed, pilot).get_params()
            self.assertEqual([key for key in params if params[key] != original[key]], ["random_state"])
            self.assertEqual(params["random_state"], seed)
        self.assertEqual(pilot["models"]["random_forest"], original)

    def test_unapproved_seed_rejected(self):
        with self.assertRaises(ValueError):
            model_for_seed(42, read_json(PILOT / "manifest.json"))


if __name__ == "__main__":
    unittest.main()
