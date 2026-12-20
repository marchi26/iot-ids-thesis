"""Focused checks for paper derivations; no synthetic result artifacts are saved."""
import unittest
import hashlib
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from build_overlap_paper import (CONFIGURATIONS, ERRORS, PILOT, build, contribution_data,
                                contrast_data, cost_projection, render_template, select_one, summary_table)


class PaperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics = pd.read_csv(PILOT / "metrics.csv")
        cls.pairs = pd.read_csv(PILOT / "analysis/paired_comparisons.csv")
        cls.changes = pd.read_csv(ERRORS / "class_changes.csv")
        cls.timings = pd.read_csv(PILOT / "timings.csv")

    def test_all_models_and_controls_are_retained(self):
        actual = summary_table(self.metrics, self.changes)
        self.assertEqual(len(actual), 14)
        self.assertEqual(set(actual.configuration), {c.removeprefix("fixed_") for c in CONFIGURATIONS})
        self.assertEqual(set(actual.test_rows), {42209})

    def test_operational_counts_match_class_counts(self):
        actual = summary_table(self.metrics, self.changes)
        for model, expected in [("LR", (1493, 146)), ("RF", (29, 72))]:
            row = select_one(actual, model=model, configuration="B")
            self.assertEqual((row.false_alarms, row.missed_attacks), expected)

    def test_diagnostic_metrics_do_not_enter_test_table(self):
        changed = self.metrics.copy()
        changed.loc[changed.phase == "diagnostic", "macro_f1"] = -100
        pd.testing.assert_frame_equal(summary_table(changed, self.changes), summary_table(self.metrics, self.changes))

    def test_changed_operational_count_is_rejected(self):
        changed = self.metrics.copy()
        changed.loc[(changed.phase == "refit") & (changed.configuration == "fixed_B")
                    & (changed.model == "random_forest") & (changed.subgroup == "all"), "fpr"] = .5
        with self.assertRaisesRegex(ValueError, "False-alarm"):
            summary_table(changed, self.changes)

    def test_duplicate_metric_identity_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Expected one row"):
            summary_table(pd.concat([self.metrics, self.metrics]), self.changes)

    def test_changed_paired_estimate_is_rejected(self):
        changed = self.pairs.copy()
        changed.loc[0, "estimate"] += .1
        with self.assertRaisesRegex(ValueError, "contrast mismatch"):
            contrast_data(changed, self.metrics)

    def test_missing_control_is_rejected(self):
        changed = self.changes[self.changes.configuration != "fixed_C_1009"]
        with self.assertRaisesRegex(ValueError, "Missing per-class"):
            contribution_data(changed, self.metrics)

    def test_class_contributions_sum_to_macro_change(self):
        actual = contribution_data(self.changes, self.metrics)
        self.assertEqual(len(actual), 10)
        self.assertTrue(np.all(actual.groups <= actual.rows))
        difference = select_one(self.pairs, model="random_forest", subgroup="exposed",
                                metric="macro_f1", contrast="B_minus_A").estimate
        self.assertAlmostEqual(actual.B_minus_A_contribution_pp.sum(), 100 * difference, places=10)

    def test_cost_is_projection_for_56_fits_not_measurement(self):
        actual = cost_projection(self.timings)
        self.assertEqual(actual.proposed_new_fits.sum(), 56)
        self.assertAlmostEqual(actual.projected_fit_total_seconds.sum(),
                               4 * actual.observed_fit_total_seconds.sum(), places=10)
        self.assertEqual(set(actual.status), {"projection_only_not_executed"})

    def test_duplicate_or_negative_timing_is_rejected(self):
        with self.assertRaises(ValueError):
            cost_projection(pd.concat([self.timings, self.timings]))
        changed = self.timings.copy()
        changed.loc[changed.model == "random_forest", "fit_total_seconds"] = -1
        with self.assertRaises(ValueError):
            cost_projection(changed)

    def test_template_cannot_leave_unresolved_values(self):
        self.assertEqual(render_template("Value {{value}}", {"value": 2}), "Value 2")
        with self.assertRaises(ValueError):
            render_template("Value {{missing}}", {})

    def test_historical_output_directory_is_rejected(self):
        with self.assertRaises(ValueError):
            build(PILOT)

    def test_line_endings_accepted_but_real_changes_rejected(self):
        from verify_overlap_paper import equivalent_text
        original = b"line one\r\nline two\n"
        normalized = original.replace(b"\r\n", b"\n")
        digest = hashlib.sha256(original).hexdigest()
        digest_lf = hashlib.sha256(normalized).hexdigest()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.md"
            path.write_bytes(normalized)
            self.assertEqual(equivalent_text(path, digest, digest_lf), "LF_CRLF_only")
            path.write_bytes(normalized + b"real change\n")
            with self.assertRaises(ValueError):
                equivalent_text(path, digest, digest_lf)


if __name__ == "__main__":
    unittest.main()
