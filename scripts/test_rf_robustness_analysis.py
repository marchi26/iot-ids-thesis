"""Synthetic regression tests for seed comparisons; no training or result files."""
import unittest

import numpy as np
import pandas as pd

from analyze_rf_robustness import (ALL_SEEDS, METRICS, SUBGROUPS, class_contrasts,
                                    contrasts_from_metrics, decomposition, primary_table,
                                    seed_summaries, validate_predictions)
from run_overlap_pilot import CONFIGURATIONS


def synthetic_metrics():
    rows = []
    for seed in ALL_SEEDS:
        for subgroup in SUBGROUPS:
            for index, config in enumerate(CONFIGURATIONS):
                value = [0.8, 0.6, 0.5, 0.6, 0.7, 0.8, 0.9][index]
                if seed == 1103:
                    value += 0.05 if config == "fixed_B" else 0
                rows.append({"seed": seed, "phase": "refit", "subgroup": subgroup,
                             "configuration": config, "rows": 100, "groups": 50,
                             **{metric: value for metric in METRICS}})
    return pd.DataFrame(rows)


class AnalysisTests(unittest.TestCase):
    def test_control_mean_and_each_control_retained(self):
        contrasts = contrasts_from_metrics(synthetic_metrics())
        part = contrasts[(contrasts.seed == 1601) & (contrasts.subgroup == "exposed")
                         & (contrasts.metric == "macro_f1")].set_index("contrast")
        self.assertAlmostEqual(part.loc["B_minus_A", "delta"], -0.2)
        self.assertAlmostEqual(part.loc["B_minus_mean_C", "delta"], -0.1)
        self.assertAlmostEqual(part.loc["B_minus_fixed_C_601", "delta"], 0.1)
        self.assertAlmostEqual(part.loc["B_minus_fixed_C_1009", "delta"], -0.3)
        self.assertEqual(len(part), 7)
        self.assertEqual(len(contrasts), 5 * 3 * 7 * len(METRICS))

    def test_missing_control_rejected(self):
        metrics = synthetic_metrics()
        with self.assertRaises(ValueError):
            contrasts_from_metrics(metrics[metrics.configuration != "fixed_C_1009"])

    def test_duplicate_control_rejected(self):
        metrics = synthetic_metrics()
        with self.assertRaises(ValueError):
            contrasts_from_metrics(pd.concat([metrics, metrics.iloc[[0]]]))

    def test_cohorts_are_separate(self):
        summary = seed_summaries(contrasts_from_metrics(synthetic_metrics()))
        subset = summary[(summary.subgroup == "exposed") & (summary.metric == "macro_f1")
                         & (summary.contrast == "B_minus_A")].set_index("cohort")
        self.assertEqual(subset.loc["new_seeds_only", "seed_count"], 4)
        self.assertEqual(subset.loc["including_pilot", "seed_count"], 5)
        self.assertAlmostEqual(subset.loc["new_seeds_only", "mean"], -0.2)
        self.assertAlmostEqual(subset.loc["including_pilot", "mean"], -0.19)
        self.assertAlmostEqual(subset.loc["including_pilot", "sample_std"], np.std([-.15, -.2, -.2, -.2, -.2], ddof=1))

    def test_sign_changes_not_filtered(self):
        contrasts = contrasts_from_metrics(synthetic_metrics())
        selector = (contrasts.seed == 1613) & (contrasts.contrast == "B_minus_A")
        contrasts.loc[selector, "delta"] = 0.01
        summary = seed_summaries(contrasts)
        row = summary[(summary.cohort == "new_seeds_only") & (summary.subgroup == "exposed")
                      & (summary.metric == "macro_f1") & (summary.contrast == "B_minus_A")].iloc[0]
        self.assertEqual((row.negative, row.zero, row.positive), (3, 0, 1))

    def test_primary_table_units_and_support(self):
        metrics = synthetic_metrics()
        primary = primary_table(metrics, contrasts_from_metrics(metrics))
        row = primary[(primary.seed == 1601) & (primary.subgroup == "exposed")].iloc[0]
        self.assertEqual((row.rows, row.groups), (100, 50))
        self.assertAlmostEqual(row.B_minus_A_pp, -20.)
        self.assertAlmostEqual(row.B_minus_mean_C_pp, -10.)
        self.assertEqual(len(primary), 15)

    def test_decomposition_signed_ratio_not_clipped(self):
        changes = pd.DataFrame({"seed": [1601, 1601], "subgroup": ["exposed"] * 2,
                                "contrast": ["B_minus_A"] * 2, "class": ["injection", "normal"],
                                "macro_f1_contribution_pp": [-2., 1.]})
        contrasts = pd.DataFrame({"seed": [1601], "subgroup": ["exposed"], "contrast": ["B_minus_A"],
                                  "metric": ["macro_f1"], "delta": [-.01]})
        result = decomposition(changes, contrasts).iloc[0]
        self.assertEqual(result.signed_ratio_percent, 200.)
        self.assertEqual(result.ratio_interpretation, "share_of_net_decrease")

    def test_zero_denominator_is_undefined(self):
        changes = pd.DataFrame({"seed": [1601, 1601], "subgroup": ["exposed"] * 2,
                                "contrast": ["B_minus_A"] * 2, "class": ["injection", "normal"],
                                "macro_f1_contribution_pp": [-1., 1.]})
        contrasts = pd.DataFrame({"seed": [1601], "subgroup": ["exposed"], "contrast": ["B_minus_A"],
                                  "metric": ["macro_f1"], "delta": [0.]})
        result = decomposition(changes, contrasts).iloc[0]
        self.assertTrue(np.isnan(result.signed_ratio_percent))
        self.assertEqual(result.ratio_interpretation, "undefined_zero_denominator")

    def test_class_means_and_contributions(self):
        rows = []
        for seed in ALL_SEEDS:
            for subgroup in SUBGROUPS:
                for index, config in enumerate(CONFIGURATIONS):
                    for label in ("injection", "normal"):
                        value = [.8, .6, .5, .6, .7, .8, .9][index]
                        rows.append({"seed": seed, "phase": "refit", "subgroup": subgroup,
                                     "configuration": config, "class": label, "rows": 10, "groups": 7,
                                     **{key: value for key in ("precision", "recall", "f1", "tp", "fp", "fn")}})
        changes = class_contrasts(pd.DataFrame(rows))
        row = changes[(changes.seed == 1601) & (changes.subgroup == "exposed")
                      & (changes.contrast == "B_minus_mean_C") & (changes["class"] == "injection")].iloc[0]
        self.assertAlmostEqual(row.delta_f1, -.1)
        self.assertAlmostEqual(row.macro_f1_contribution_pp, -5.)
        self.assertEqual((row.rows, row.groups), (10, 7))

    def prediction_fixture(self):
        frame = pd.DataFrame({"row_id": [3, 4], "group_id": [8, 9], "y_true": ["attack", "normal"],
                              "y_pred": ["attack", "normal"], "exposed_to_A": [True, False],
                              "probability_attack": [.8, .2], "probability_normal": [.2, .8]})
        membership = frame.rename(columns={"y_true": "class"}).set_index("row_id")
        exposure = frame.set_index("row_id")[["exposed_to_A"]]
        return frame, membership, exposure

    def test_prediction_validation(self):
        frame, membership, exposure = self.prediction_fixture()
        validate_predictions(frame, np.array([3, 4]), membership, exposure, ["attack", "normal"], "refit")

    def test_row_reordering_rejected(self):
        frame, membership, exposure = self.prediction_fixture()
        with self.assertRaises(ValueError):
            validate_predictions(frame.iloc[::-1], np.array([3, 4]), membership, exposure, ["attack", "normal"], "refit")

    def test_probability_label_mismatch_rejected(self):
        frame, membership, exposure = self.prediction_fixture()
        frame.loc[0, "y_pred"] = "normal"
        with self.assertRaises(ValueError):
            validate_predictions(frame, np.array([3, 4]), membership, exposure, ["attack", "normal"], "refit")

    def test_exposure_change_rejected(self):
        frame, membership, exposure = self.prediction_fixture()
        frame.loc[0, "exposed_to_A"] = False
        with self.assertRaises(ValueError):
            validate_predictions(frame, np.array([3, 4]), membership, exposure, ["attack", "normal"], "refit")


if __name__ == "__main__":
    unittest.main()
