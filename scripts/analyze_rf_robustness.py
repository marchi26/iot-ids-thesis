"""Verify saved RF predictions and summarize every approved seed without fitting."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

from audit_ton_iot_split import ROOT, git, require, sha256
from build_overlap_partitions import save_csv
from explain_overlap_errors import class_metrics, compare, table, validate_pair
from run_overlap_pilot import CONFIGURATIONS, PARTITIONS, evaluation_tables, rows_for_fit, utc_now, write_json
from run_rf_robustness import (OUTPUT, PILOT, PROTOCOL, SEEDS, fit_directory, model_for_seed,
                               plan, protected_snapshot, read_json, snapshot)
from verify_overlap_partitions import verify_source
from verify_overlap_pilot import close, independent_metrics

DESTINATION = OUTPUT.parent / "analysis"
ALL_SEEDS = (1103, *SEEDS)
METRICS = ("accuracy", "macro_f1", "weighted_f1", "balanced_accuracy", "macro_precision",
           "fpr", "fnr", "false_alarms", "missed_attacks")
SUBGROUPS = ("all", "exposed", "non_exposed")


def cohort(seed):
    return "pilot" if seed == 1103 else "new"


def masks_for(predictions, phase):
    masks = {"all": np.ones(len(predictions), dtype=bool)}
    if phase == "refit":
        require(predictions.exposed_to_A.dtype == bool, "Exposure is not boolean")
        masks.update(exposed=predictions.exposed_to_A.to_numpy(),
                     non_exposed=~predictions.exposed_to_A.to_numpy())
    return masks


def validate_predictions(frame, evaluation, membership, exposure, classes, phase):
    require(frame.row_id.is_unique, "Duplicate prediction row_id")
    require(np.array_equal(frame.row_id, evaluation), "Prediction order/row identity changed")
    require(np.array_equal(frame.group_id, membership.loc[evaluation, "group_id"]), "Prediction groups changed")
    require(np.array_equal(frame.y_true, membership.loc[evaluation, "class"]), "Ground truth changed")
    probabilities = frame[[f"probability_{label}" for label in classes]].to_numpy()
    require(np.isfinite(probabilities).all() and (probabilities >= 0).all()
            and (probabilities <= 1).all(), "Invalid probabilities")
    close(probabilities.sum(axis=1), 1., "Probability sum mismatch")
    require(np.array_equal(frame.y_pred, np.asarray(classes)[probabilities.argmax(axis=1)]),
            "Probabilities/predicted class mismatch")
    if phase == "refit":
        require(frame.exposed_to_A.dtype == bool, "Exposure is not boolean")
        require(np.array_equal(frame.exposed_to_A, exposure.loc[evaluation, "exposed_to_A"]), "Exposure changed")


def contrasts_from_metrics(metrics):
    selected = metrics[metrics.phase == "refit"]
    rows = []
    for seed in ALL_SEEDS:
        for subgroup in SUBGROUPS:
            block = selected[(selected.seed == seed) & (selected.subgroup == subgroup)]
            require(len(block) == 7 and set(block.configuration) == set(CONFIGURATIONS), "Incomplete A/B/5C metrics")
            block = block.set_index("configuration")
            references = [("B_minus_A", block.loc["fixed_A"]),
                          ("B_minus_mean_C", block.loc[CONFIGURATIONS[2:], list(METRICS)].mean())]
            references += [(f"B_minus_{name}", block.loc[name]) for name in CONFIGURATIONS[2:]]
            for contrast, reference in references:
                for metric in METRICS:
                    b, value = float(block.loc["fixed_B", metric]), float(reference[metric])
                    rows.append({"seed": seed, "cohort": cohort(seed), "subgroup": subgroup,
                                 "contrast": contrast, "metric": metric, "B": b,
                                 "reference": value, "delta": b - value,
                                 "unit": "count" if metric in ("false_alarms", "missed_attacks") else "fraction"})
    return pd.DataFrame(rows)


def seed_summaries(contrasts):
    summaries = []
    for name, seeds in (("new_seeds_only", SEEDS), ("including_pilot", ALL_SEEDS)):
        selected = contrasts[contrasts.seed.isin(seeds)]
        for keys, values in selected.groupby(["subgroup", "contrast", "metric", "unit"], sort=True):
            require(set(values.seed) == set(seeds) and len(values) == len(seeds), "Incomplete seed summary")
            numbers = values.delta.to_numpy()
            summaries.append({"cohort": name, "seed_count": len(seeds), "seeds": ";".join(map(str, seeds)),
                              **dict(zip(("subgroup", "contrast", "metric", "unit"), keys)),
                              "mean": numbers.mean(), "sample_std": numbers.std(ddof=1),
                              "minimum": numbers.min(), "maximum": numbers.max(),
                              "negative": int((numbers < 0).sum()), "zero": int((numbers == 0).sum()),
                              "positive": int((numbers > 0).sum())})
    return pd.DataFrame(summaries)


def primary_table(metrics, contrasts):
    rows = []
    for seed in ALL_SEEDS:
        for subgroup in SUBGROUPS:
            values = metrics[(metrics.phase == "refit") & (metrics.seed == seed)
                             & (metrics.subgroup == subgroup)].set_index("configuration")
            cs = values.loc[CONFIGURATIONS[2:], "macro_f1"]
            differences = contrasts[(contrasts.seed == seed) & (contrasts.subgroup == subgroup)
                                    & (contrasts.metric == "macro_f1")].set_index("contrast")
            rows.append({"seed": seed, "cohort": cohort(seed), "subgroup": subgroup,
                         "rows": int(values.loc["fixed_A", "rows"]), "groups": int(values.loc["fixed_A", "groups"]),
                         "A_macro_f1": values.loc["fixed_A", "macro_f1"],
                         "B_macro_f1": values.loc["fixed_B", "macro_f1"],
                         "C_mean_macro_f1": cs.mean(), "C_min_macro_f1": cs.min(), "C_max_macro_f1": cs.max(),
                         "B_minus_A_pp": 100 * differences.loc["B_minus_A", "delta"],
                         "B_minus_mean_C_pp": 100 * differences.loc["B_minus_mean_C", "delta"]})
    return pd.DataFrame(rows)


def class_contrasts(per_class):
    rows = []
    for seed in ALL_SEEDS:
        for subgroup in SUBGROUPS:
            block = per_class[(per_class.phase == "refit") & (per_class.seed == seed) & (per_class.subgroup == subgroup)]
            classes = block["class"].unique()
            for label in classes:
                selected = block[block["class"] == label].set_index("configuration")
                require(len(selected) == 7, "Incomplete class controls")
                fields = ["precision", "recall", "f1", "tp", "fp", "fn"]
                references = [("B_minus_A", selected.loc["fixed_A"]),
                              ("B_minus_mean_C", selected.loc[CONFIGURATIONS[2:], fields].mean())]
                references += [(f"B_minus_{name}", selected.loc[name]) for name in CONFIGURATIONS[2:]]
                for contrast, reference in references:
                    b = selected.loc["fixed_B"]
                    row = {"seed": seed, "cohort": cohort(seed), "subgroup": subgroup,
                           "contrast": contrast, "class": label, "rows": int(b.rows), "groups": int(b.groups)}
                    for metric in fields:
                        row[f"B_{metric}"] = b[metric]
                        row[f"reference_{metric}"] = reference[metric]
                        row[f"delta_{metric}"] = b[metric] - reference[metric]
                    row["macro_f1_contribution_pp"] = 100 * row["delta_f1"] / len(classes)
                    rows.append(row)
    return pd.DataFrame(rows)


def decomposition(changes, contrasts):
    rows = []
    for (seed, subgroup, contrast), values in changes.groupby(["seed", "subgroup", "contrast"], sort=True):
        delta = values.macro_f1_contribution_pp.sum()
        rare = values[values["class"].isin(["injection", "ddos", "mitm"])].macro_f1_contribution_pp.sum()
        expected = contrasts[(contrasts.seed == seed) & (contrasts.subgroup == subgroup)
                             & (contrasts.contrast == contrast) & (contrasts.metric == "macro_f1")]
        require(len(expected) == 1, "Missing Macro-F1 contrast")
        close(delta, 100 * expected.iloc[0].delta, "Class contributions do not sum to Macro-F1 contrast")
        rows.append({"seed": seed, "subgroup": subgroup, "contrast": contrast,
                     "net_macro_f1_delta_pp": delta, "three_class_contribution_pp": rare,
                     "signed_ratio_percent": 100 * rare / delta if delta != 0 else np.nan,
                     "ratio_interpretation": "share_of_net_decrease" if delta < 0 else
                     "not_a_decrease" if delta > 0 else "undefined_zero_denominator"})
    return pd.DataFrame(rows)


def write_report(destination, primary, summaries, times, campaign):
    def format_primary(frame):
        return table(["Seed", "Subset", "A Macro-F1", "B Macro-F1", "Mean C", "B-A (pp)", "B-mean(C) (pp)"],
                     [[row.seed, row.subgroup, f"{row.A_macro_f1:.6f}", f"{row.B_macro_f1:.6f}",
                       f"{row.C_mean_macro_f1:.6f}", f"{row.B_minus_A_pp:+.4f}", f"{row.B_minus_mean_C_pp:+.4f}"]
                      for row in frame.itertuples()])

    selected = summaries[(summaries.metric == "macro_f1")
                         & summaries.contrast.isin(["B_minus_A", "B_minus_mean_C"])]
    summary = table(["Seeds", "Subset", "Contrast", "Mean (pp)", "Sample SD (pp)", "Min (pp)", "Max (pp)", "Negative/zero/positive"],
                    [[row.cohort, row.subgroup, row.contrast, f"{100*row.mean:+.4f}", f"{100*row.sample_std:.4f}",
                      f"{100*row.minimum:+.4f}", f"{100*row.maximum:+.4f}", f"{row.negative}/{row.zero}/{row.positive}"]
                     for row in selected.itertuples()])
    exposed = selected[(selected.cohort == "new_seeds_only") & (selected.subgroup == "exposed")]
    consistency = "Both exposed-subgroup contrasts are negative for all four new seeds." if (exposed.negative == 4).all() else (
        "The exposed-subgroup decrease is not uniform across all four new seeds and both contrasts; "
        "the table reports every sign, including zero or positive differences.")
    new_times = times[times.cohort == "new"]
    text = f"""# RF model-seed robustness on the fixed TON_IoT test

## Scope and execution

The supervisor approved this check on 1 December 2026 ([Trello]({campaign['approval_url']})).
The four new seeds are 1601, 1607, 1609 and 1613. All 56 fits completed: seven diagnostic fits and seven full-pool refits per seed, using A, B and all five C controls. RF parameters, preprocessing and saved row order are unchanged except for the model seed. The 28 new test prediction files and 28 diagnostic files are stored separately from the original pilot. No LR fit, tuning, random/group-disjoint comparison or new bootstrap was run.

Only refit test predictions enter the following comparisons. Diagnostic results are retained separately in the full metric tables and were not used for selection. The fixed test contains 42,209 rows; 6,963 are exposed to A and 35,246 are not. Exposure is not recomputed separately for B or C.

## Four new seeds

{format_primary(primary[primary.cohort == 'new'])}

## Historical pilot, not retrained

{format_primary(primary[primary.cohort == 'pilot'])}

## Across-seed summaries

{summary}

These are descriptive means, sample standard deviations and ranges, not confidence intervals. The four-seed summary excludes the pilot observation that motivated the check. The five-seed summary includes it explicitly. A mean across controls or seeds is a mean of metrics, not an ensemble of predictions. Complete B-minus-each-C comparisons, secondary metrics and operational false-alarm/missed-attack counts are in `contrasts.csv`.

## Reading the result

{consistency} This describes sensitivity to the tested RF seeds on one fixed sample; it is not a significance test or an independent replication on new data. Small or sign-changing global differences must be reported alongside local differences, not treated as equivalence or hidden by averaging.

`class_contrasts.csv` retains precision, recall, F1, TP/FP/FN and row/group support for all ten classes. `class_decomposition.csv` reports signed absolute contributions and their net denominator; ratios are not clipped and are not described as shares of a decrease when the net change is positive. The injection/ddos/mitm pattern was identified in the pilot, not selected anew here. Their exposed supports remain 10/7, 5/5 and 2/2 rows/groups. Paired A-to-B and A-to-each-C transitions are in `error_transitions.csv` and `prediction_transitions.csv`. Group counts across classes or transition categories must not be added as independent units.

The frozen test, scarce rare-class support, conflicting labels and B's diagnostic use of test feature groups limit the interpretation. C matches training-pool removal counts by class, not every distributional difference. Model seeds do not create independent datasets; the seed-by-control comparisons are not independent samples. Historical bootstrap intervals are not replaced or combined with seed dispersion.

## Runtime and verification

New model fitting: {new_times.model_fit_seconds.sum():.2f} seconds. Complete per-fit cycles: {new_times.fit_total_seconds.sum():.2f} seconds. Campaign elapsed time including preflight: {campaign['elapsed_seconds_including_preflight']:.2f} seconds. All fits ran sequentially with one native thread and RF `n_jobs=1`; machine load and peak memory were not measured. No warnings were recorded. Downstream analysis time is separate from campaign time.

Every saved prediction file was checked against frozen row/group IDs, labels, exposure and probability argmax. Metrics were independently recomputed with scikit-learn, class supports and confusion matrices checked, and preprocessing identities compared with the historical pilot for each configuration/phase. The pilot and partition artifacts remain unchanged. `manifest.json` identifies sources, inputs, checks and output hashes. Results are derived only from saved executed fits.
"""
    (destination / "report.md").write_text(text, encoding="utf-8", newline="\n")


def analyze(directory, destination):
    require(not destination.exists(), f"Output exists; refusing to overwrite: {destination}")
    require(not destination.is_relative_to(directory), "Analysis must remain outside the campaign directory")
    started = utc_now()
    test_records = []
    for name in ("test_rf_robustness.py", "test_rf_robustness_analysis.py", "test_overlap_partitions.py",
                 "test_overlap_pilot.py", "test_overlap_analysis.py", "test_overlap_errors.py", "test_overlap_paper.py"):
        script = ROOT / "scripts" / name
        result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
        require(result.returncode == 0, f"Tests failed: {name}: {result.stdout} {result.stderr}")
        test_records.append({"script": name, "source_sha256": sha256(script), "exit_code": result.returncode,
                             "output": result.stdout + result.stderr})
    campaign = read_json(directory / "manifest.json")
    pilot = read_json(PILOT / "manifest.json")
    require(campaign["status"] == "completed" and campaign["completed_fits"] == campaign["planned_fits"] == 56,
            "Campaign is incomplete; no complete-result table can be generated")
    require(campaign["seeds"] == list(SEEDS) and campaign["configurations"] == CONFIGURATIONS
            and campaign["phases"] == ["diagnostic", "refit"], "Campaign scope changed")
    require(campaign["classes"] == pilot["classes"], "Class order changed")
    require(sha256(PILOT / "manifest.json") == campaign["pilot_manifest_sha256"], "Pilot manifest changed")
    require(sha256(PARTITIONS / "manifest.json") == campaign["partition_manifest_sha256"], "Partitions changed")
    require(sha256(PROTOCOL) == campaign["protocol_sha256"], "Approved protocol changed")
    require(protected_snapshot() == campaign["protected_files_sha256"], "Historical files changed")
    for source in (campaign, pilot):
        for name, digest in source["source_sha256"].items():
            verify_source(ROOT / name, digest)
    for folder, source in ((directory, campaign), (PILOT, pilot)):
        for name, digest in source["artifacts_sha256"].items():
            require(sha256(folder / name) == digest, f"Artifact changed: {folder}/{name}")
    require(len(list((directory / "fits").glob("*/fit.json"))) == 56, "Unexpected number of fit files")
    preserved = snapshot(directory)
    membership = pd.read_csv(PARTITIONS / "row_groups.csv.gz").set_index("row_id")
    indices = pd.read_csv(PARTITIONS / "partition_indices.csv.gz")
    exposure = pd.read_csv(PARTITIONS / "fixed_test_subgroups.csv.gz").set_index("row_id")
    classes = pilot["classes"]
    historical_metrics = pd.read_csv(PILOT / "metrics.csv")
    historical_times = pd.read_csv(PILOT / "timings.csv")
    overall, per_class, matrices, timings, frames = [], [], [], [], {}
    fit_checks = 0
    all_fits = [(1103, phase, configuration) for phase in ("diagnostic", "refit") for configuration in CONFIGURATIONS] + plan()
    for seed, phase, configuration in all_fits:
        folder = (PILOT / "fits" / f"{phase}__{configuration}__random_forest" if seed == 1103
                  else fit_directory(directory, seed, phase, configuration))
        fit = read_json(folder / "fit.json")
        require((fit["phase"], fit["configuration"], fit["model"]) == (phase, configuration, "random_forest"), "Fit identity mismatch")
        expected_params = (pilot["models"]["random_forest"] if seed == 1103 else model_for_seed(seed, pilot).get_params())
        require(fit["params"] == expected_params and not fit["warnings"], "Parameters differ or warning requires review")
        if seed != 1103:
            require(fit["seed"] == seed and campaign["models_by_seed"][str(seed)] == expected_params, "Seed mismatch")
        train, evaluation = rows_for_fit(indices, configuration, phase)
        require(fit["train_rows"] == len(train) and fit["evaluation_rows"] == len(evaluation), "Fit counts differ")
        for name, key in (("predictions.csv.gz", "predictions_sha256"), ("preprocessing.json", "preprocessing_sha256")):
            require(sha256(folder / name) == fit[key], f"Fit artifact hash differs: {name}")
        preprocessing = read_json(folder / "preprocessing.json")
        require(preprocessing["fit_row_ids_sha256"] == hashlib.sha256(train.astype("<i8").tobytes()).hexdigest(), "Fit row hash differs")
        require(preprocessing == read_json(PILOT / "fits" / f"{phase}__{configuration}__random_forest" / "preprocessing.json"),
                "Preprocessor changed")
        require(len(preprocessing["encoded_feature_names"]) == fit["encoded_features"], "Feature count differs")
        frame = pd.read_csv(folder / "predictions.csv.gz")
        validate_predictions(frame, evaluation, membership, exposure, classes, phase)
        meta = {"seed": seed, "cohort": cohort(seed), "phase": phase, "configuration": configuration, "model": "random_forest"}
        values, _, cm = evaluation_tables(frame, classes, meta)
        matrices.extend(cm)
        for subgroup, mask in masks_for(frame, phase).items():
            selected = frame.loc[mask]
            independent = independent_metrics(selected.y_true, selected.y_pred, classes)
            calculated = next(row for row in values if row["subgroup"] == subgroup)
            close([calculated[key] for key in independent], list(independent.values()), "Independent metrics differ")
            if seed == 1103:
                saved = historical_metrics[(historical_metrics.phase == phase) & (historical_metrics.configuration == configuration)
                                           & (historical_metrics.model == "random_forest") & (historical_metrics.subgroup == subgroup)]
                require(len(saved) == 1, "Historical metric missing")
                close(saved.iloc[0][list(independent)].to_numpy(dtype=float), list(independent.values()), "Historical metrics differ")
            normal = selected.y_true.eq("normal")
            calculated["false_alarms"] = int((normal & selected.y_pred.ne("normal")).sum())
            calculated["missed_attacks"] = int((~normal & selected.y_pred.eq("normal")).sum())
            detail = class_metrics(selected, classes).reset_index()
            for key, value in {**meta, "subgroup": subgroup}.items():
                detail[key] = value
            per_class.extend(detail.to_dict("records"))
            matrix = confusion_matrix(selected.y_true, selected.y_pred, labels=classes)
            saved_cm = pd.DataFrame([row for row in cm if row["subgroup"] == subgroup]).pivot(
                index="true_class", columns="predicted_class", values="count").loc[classes, classes]
            require(np.array_equal(matrix, saved_cm), "Confusion matrix differs")
        overall.extend(values)
        require(all(np.isfinite(v) and v >= 0 for v in fit["timings"].values()), "Invalid fit timings")
        if seed == 1103:
            saved = historical_times[(historical_times.phase == phase) & (historical_times.configuration == configuration)
                                     & (historical_times.model == "random_forest")]
            close(saved.iloc[0][list(fit["timings"])].to_numpy(dtype=float), list(fit["timings"].values()), "Historical timing mismatch")
        timings.append({**meta, **fit["timings"], "train_rows": len(train), "evaluation_rows": len(evaluation),
                        "warning_count": len(fit["warnings"])})
        if phase == "refit":
            frames[(seed, configuration)] = frame
        fit_checks += 1
    metrics, per_class, times = pd.DataFrame(overall), pd.DataFrame(per_class), pd.DataFrame(timings)
    require(len(metrics) == 140 and len(per_class) == 1400 and fit_checks == 70, "Incomplete metric coverage")
    reference = frames[(1103, "fixed_A")]
    for frame in frames.values():
        validate_pair(reference, frame, classes)
    transitions, destinations = [], []
    for seed in ALL_SEEDS:
        for subgroup, mask in masks_for(reference, "refit").items():
            a = frames[(seed, "fixed_A")].loc[mask]
            for configuration in CONFIGURATIONS[1:]:
                _, counts, detail = compare(a, frames[(seed, configuration)].loc[mask], classes,
                                           {"seed": seed, "cohort": cohort(seed), "subgroup": subgroup,
                                            "configuration": configuration, "model": "random_forest"})
                transitions.extend(counts)
                destinations.append(detail)
    contrasts = contrasts_from_metrics(metrics)
    summaries = seed_summaries(contrasts)
    primary = primary_table(metrics, contrasts)
    changes = class_contrasts(per_class)
    components = decomposition(changes, contrasts)
    outputs = {"metrics.csv": metrics, "per_class_metrics.csv": per_class,
               "confusion_matrices.csv": pd.DataFrame(matrices), "timings.csv": times,
               "primary_comparisons.csv": primary, "contrasts.csv": contrasts, "seed_summary.csv": summaries,
               "class_contrasts.csv": changes, "class_decomposition.csv": components,
               "error_transitions.csv": pd.DataFrame(transitions),
               "prediction_transitions.csv": pd.concat(destinations, ignore_index=True)}
    destination.mkdir(parents=True)
    for name, values in outputs.items():
        save_csv(values, destination / name)
    write_report(destination, primary, summaries, times, campaign)
    require(snapshot(directory) == preserved, "Campaign artifacts changed during analysis")
    require(protected_snapshot() == campaign["protected_files_sha256"], "Historical artifacts changed during analysis")
    sources = [Path(__file__), ROOT / "scripts/explain_overlap_errors.py", ROOT / "scripts/verify_overlap_pilot.py",
               ROOT / "scripts/run_overlap_pilot.py", ROOT / "scripts/run_rf_robustness.py",
               ROOT / "scripts/test_rf_robustness_analysis.py"]
    manifest = {"stage": "SPLIT-03 RF robustness analysis", "status": "completed", "training_executed": False,
                "started_at_utc": started, "finished_at_utc": utc_now(), "execution_commit": git("rev-parse", "HEAD"),
                "working_tree_status": git("status", "--porcelain=v1", "--untracked-files=all"),
                "campaign_manifest_sha256": sha256(directory / "manifest.json"),
                "pilot_manifest_sha256": sha256(PILOT / "manifest.json"),
                "source_sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in sources},
                "packages": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "scikit-learn")},
                "synthetic_tests": test_records,
                "checks": {"fit_artifacts_checked": fit_checks, "new_fits": 56, "historical_fits": 14,
                           "metric_sets_independently_recomputed": len(metrics), "paired_test_files": len(frames),
                           "historical_files_unchanged": True, "campaign_files_unchanged": True,
                           "transition_supports_and_class_contributions": "PASS"},
                "artifacts_sha256": snapshot(destination)}
    write_json(destination / "manifest.json", manifest)
    print(f"PASS: {fit_checks} fits checked; {len(metrics)} metric sets recomputed; {len(frames)} aligned test files.")
    print(primary.to_string(index=False))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=OUTPUT)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    args = parser.parse_args()
    analyze(args.directory.resolve(), args.output.resolve())
