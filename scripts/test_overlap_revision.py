"""Check revised manuscript derivations against executed RF results; no fits."""
import unittest

import pandas as pd

from build_overlap_revision import ANALYSIS, CAMPAIGN, read_json, revision_values


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics = pd.read_csv(ANALYSIS / "metrics.csv")
        cls.primary = pd.read_csv(ANALYSIS / "primary_comparisons.csv")
        cls.summary = pd.read_csv(ANALYSIS / "seed_summary.csv")
        cls.campaign = read_json(CAMPAIGN / "manifest.json")

    def test_seed_order_and_cohorts(self):
        table, values = revision_values(self.metrics, self.primary, self.summary, self.campaign)
        self.assertEqual(table.seed.tolist(), [1601, 1607, 1609, 1613, 1103])
        self.assertEqual(table.cohort.tolist(), ["new"] * 4 + ["pilot"])
        self.assertEqual(values["exposed_ba_mean"], "-16.6748")
        self.assertEqual(values["five_ba_mean"], "-16.7447")

    def test_changed_contrast_rejected(self):
        changed = self.primary.copy()
        changed.loc[0, "B_minus_A_pp"] += 1
        with self.assertRaises(ValueError):
            revision_values(self.metrics, changed, self.summary, self.campaign)

    def test_missing_control_rejected(self):
        with self.assertRaises(ValueError):
            revision_values(self.metrics[self.metrics.configuration != "fixed_C_1009"], self.primary, self.summary, self.campaign)

    def test_changed_summary_rejected(self):
        changed = self.summary.copy()
        changed.loc[changed.metric == "macro_f1", "mean"] += .1
        with self.assertRaises(ValueError):
            revision_values(self.metrics, self.primary, changed, self.campaign)

    def test_duplicate_seed_rejected(self):
        with self.assertRaises(ValueError):
            revision_values(self.metrics, pd.concat([self.primary, self.primary.iloc[[0]]]), self.summary, self.campaign)


if __name__ == "__main__":
    unittest.main()
