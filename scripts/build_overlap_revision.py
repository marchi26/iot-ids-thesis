"""Integrate executed RF robustness results into the paper, without new fits."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from pypdf import PdfReader

from build_overlap_paper import (PACKAGE, ROOT, markdown_table, render_pdf, render_template,
                                 require, select_one, sha256, snapshot, write_csv, write_json, git)
from run_rf_robustness import OUTPUT as CAMPAIGN, SEEDS, protected_snapshot, read_json
from verify_overlap_paper import equivalent_text

REVISION = PACKAGE / "revision"
ANALYSIS = CAMPAIGN.parent / "analysis"
PILOT_PAPER = PACKAGE / "results"
COPIED = ("summary_table.csv", "contrast_plot_data.csv", "class_contribution_plot_data.csv",
          "figure_1_contrasts.png", "figure_2_class_contributions.png")


def checked_inputs():
    campaign = read_json(CAMPAIGN / "manifest.json")
    analysis = read_json(ANALYSIS / "manifest.json")
    paper = read_json(PILOT_PAPER / "manifest.json")
    require(campaign["status"] == "completed" and campaign["completed_fits"] == 56, "RF check incomplete")
    require(analysis["status"] == "completed" and analysis["checks"]["metric_sets_independently_recomputed"] == 140,
            "RF analysis incomplete")
    require(sha256(CAMPAIGN / "manifest.json") == analysis["campaign_manifest_sha256"], "RF manifest mismatch")
    require(campaign["protected_files_sha256"] == protected_snapshot(), "Historical artifacts changed")
    for folder, manifest in ((CAMPAIGN, campaign), (ANALYSIS, analysis), (PILOT_PAPER, paper)):
        for name, digest in manifest["artifacts_sha256"].items():
            require(sha256(folder / name) == digest, f"Input artifact changed: {folder / name}")
    return campaign


def revision_values(metrics, primary, summary, campaign):
    require(set(primary.seed) == {1103, *SEEDS} and len(primary) == 15, "Expected five seeds and three subgroups")
    require(not primary.duplicated(["seed", "subgroup"]).any(), "Duplicate seed/subgroup")
    rows = []
    for seed in (*SEEDS, 1103):
        row = {"seed": seed, "cohort": "pilot" if seed == 1103 else "new"}
        for subgroup in ("all", "exposed", "non_exposed"):
            point = select_one(primary, seed=seed, subgroup=subgroup)
            expected_counts = {"all": (42209, 39121), "exposed": (6963, 4158), "non_exposed": (35246, 34963)}
            require((point.rows, point.groups) == expected_counts[subgroup], "Test support changed")
            block = metrics[(metrics.seed == seed) & (metrics.phase == "refit") & (metrics.subgroup == subgroup)]
            require(len(block) == 7 and block.configuration.nunique() == 7, "Missing A/B/five C")
            indexed = block.set_index("configuration")
            a, b = indexed.loc["fixed_A", "macro_f1"], indexed.loc["fixed_B", "macro_f1"]
            controls = indexed.loc[[f"fixed_C_{s}" for s in (601, 701, 809, 907, 1009)], "macro_f1"]
            require(np.allclose([point.B_minus_A_pp, point.B_minus_mean_C_pp],
                                [100 * (b-a), 100 * (b-controls.mean())], atol=1e-10, rtol=0), "Contrast mismatch")
            row[f"{subgroup}_B_minus_A_pp"] = point.B_minus_A_pp
            row[f"{subgroup}_B_minus_mean_C_pp"] = point.B_minus_mean_C_pp
        rows.append(row)
    compact = pd.DataFrame(rows)
    shown = compact.drop(columns="cohort").copy()
    for column in shown.columns[1:]:
        shown[column] = shown[column].map(lambda value: f"{value:+.4f}")
    shown.columns = ["Seed", "Full B-A", "Full B-C", "Exposed B-A", "Exposed B-C", "Non-exp. B-A", "Non-exp. B-C"]
    values = {"robustness_table": markdown_table(shown),
              "campaign_minutes": f"{campaign['elapsed_seconds_including_preflight']/60:.2f}"}
    for prefix, subgroup, contrast, cohort in (
            ("full_ba", "all", "B_minus_A", "new_seeds_only"),
            ("full_bc", "all", "B_minus_mean_C", "new_seeds_only"),
            ("exposed_ba", "exposed", "B_minus_A", "new_seeds_only"),
            ("exposed_bc", "exposed", "B_minus_mean_C", "new_seeds_only"),
            ("five_ba", "exposed", "B_minus_A", "including_pilot"),
            ("five_bc", "exposed", "B_minus_mean_C", "including_pilot")):
        saved = select_one(summary, cohort=cohort, subgroup=subgroup, contrast=contrast, metric="macro_f1")
        seeds = (1103, *SEEDS) if cohort == "including_pilot" else SEEDS
        numbers = compact.loc[compact.seed.isin(seeds), f"{subgroup}_{contrast}_pp"].to_numpy()
        expected = [numbers.mean(), numbers.std(ddof=1), numbers.min(), numbers.max()]
        require(saved.seed_count == len(seeds) and np.allclose(
            100 * saved[["mean", "sample_std", "minimum", "maximum"]].to_numpy(dtype=float), expected,
            atol=1e-10, rtol=0), "Seed summary mismatch")
        for field, value in zip(("mean", "sd", "min", "max"), expected):
            values[f"{prefix}_{field}"] = f"{value:.4f}" if field == "sd" else f"{value:+.4f}"
    new = compact[compact.cohort == "new"]
    require((new.exposed_B_minus_A_pp < 0).all() and (new.exposed_B_minus_mean_C_pp < 0).all(),
            "Revise interpretation: exposed signs differ")
    require(new.all_B_minus_A_pp.min() < 0 < new.all_B_minus_A_pp.max()
            and new.all_B_minus_mean_C_pp.min() < 0 < new.all_B_minus_mean_C_pp.max(),
            "Revise interpretation: global sign change differs")
    return compact, values


def exposed_class_share(predictions, saved):
    a, b = predictions
    identity = ["row_id", "group_id", "y_true", "exposed_to_A"]
    require(len(a) == 42209 and a.row_id.is_unique and a[identity].equals(b[identity]),
            "A/B test rows do not match")
    require(a.exposed_to_A.dtype == bool and a.exposed_to_A.sum() == 6963,
            "Unexpected exposed test set")
    classes = sorted(a.y_true.unique())
    supports = {"injection": (10, 7), "ddos": (5, 5), "mitm": (2, 2)}
    exposed_a, exposed_b = a[a.exposed_to_A], b[b.exposed_to_A]
    require(len(classes) == 10 and set(exposed_a.y_true) == set(classes), "Unexpected class coverage")
    for label, support in supports.items():
        rows = exposed_a[exposed_a.y_true == label]
        require((len(rows), rows.group_id.nunique()) == support, f"Unexpected support for {label}")

    def class_f1(frame, label):
        actual = frame.y_true == label
        predicted = frame.y_pred == label
        return 2 * (actual & predicted).sum() / (actual.sum() + predicted.sum())

    contributions = {label: 100 * (class_f1(exposed_b, label) - class_f1(exposed_a, label)) / len(classes)
                     for label in classes}
    net = sum(contributions.values())
    three_class = sum(contributions[label] for label in supports)
    require(net < 0 and three_class < 0, "Expected a net exposed decrease")
    share = 100 * three_class / net
    require(np.allclose([net, three_class, share],
                        [saved.net_macro_f1_delta_pp, saved.three_class_contribution_pp, saved.signed_ratio_percent],
                        atol=1e-10, rtol=0), "Exposed class decomposition differs from saved analysis")
    return share


def build(output):
    output = output.resolve()
    require(not output.exists(), "Use a fresh output directory; do not overwrite delivered artifacts")
    require(output == REVISION / "results" or output.is_relative_to(ROOT / "build"), "Invalid output destination")
    campaign = checked_inputs()
    historical = protected_snapshot()
    rf_snapshot = snapshot(CAMPAIGN.parent)
    paths = [ANALYSIS / name for name in ("metrics.csv", "primary_comparisons.csv", "seed_summary.csv")]
    compact, values = revision_values(*(pd.read_csv(p) for p in paths), campaign)
    decomposition_path = ANALYSIS / "class_decomposition.csv"
    decomposition = pd.read_csv(decomposition_path)
    paths.append(decomposition_path)
    shares = {}
    for seed in SEEDS:
        prediction_paths = [CAMPAIGN / "fits" / f"seed_{seed}__refit__fixed_{pool}" / "predictions.csv.gz"
                            for pool in ("A", "B")]
        paths.extend(prediction_paths)
        shares[str(seed)] = exposed_class_share(
            [pd.read_csv(path, usecols=["row_id", "group_id", "y_true", "y_pred", "exposed_to_A"])
             for path in prediction_paths],
            select_one(decomposition, seed=seed, subgroup="exposed", contrast="B_minus_A"))
    values.update(exposed_share_min=f"{min(shares.values()):.2f}", exposed_share_max=f"{max(shares.values()):.2f}")
    template = REVISION / "paper.template.md"
    manuscript = render_template(template.read_text(encoding="utf-8"), values)
    require("All seeds share the same test" in manuscript and "not independent test replication" in manuscript,
            "Missing same-test limitation")
    output.mkdir(parents=True)
    for name in COPIED:
        shutil.copyfile(PILOT_PAPER / name, output / name)
    write_csv(compact, output / "rf_seed_comparisons.csv")
    (output / "paper.md").write_text(manuscript, encoding="utf-8", newline="\n")
    pages = render_pdf(manuscript, output)
    text = "\n".join(page.extract_text() for page in PdfReader(output / "paper.pdf").pages)
    require("Completed RF seed-sensitivity check" in text and "1601" in text and "1613" in text, "RF section absent from PDF")
    require("proposed next experiment" not in text, "Stale future-work statement")
    require(protected_snapshot() == historical and snapshot(CAMPAIGN.parent) == rf_snapshot, "Inputs changed")
    paths += [CAMPAIGN / "manifest.json", ANALYSIS / "manifest.json", PILOT_PAPER / "manifest.json",
              template, Path(__file__), ROOT / "scripts/build_overlap_paper.py", ROOT / "scripts/test_overlap_revision.py"]
    paths += [PILOT_PAPER / name for name in COPIED]
    write_json(output / "manifest.json", {
        "stage": "SPLIT-03 manuscript revision integrating completed RF robustness", "training_executed": False,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(), "execution_commit": git("rev-parse", "HEAD"),
        "working_tree_status": git("status", "--short"), "branch": git("branch", "--show-current"),
        "packages": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "reportlab", "pypdf")},
        "inputs_sha256": {p.relative_to(ROOT).as_posix(): sha256(p) for p in paths},
        "text_inputs_sha256_lf": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                 for p in paths if p.suffix in (".md", ".py")},
        "historical_files_unchanged": True, "rf_artifacts_unchanged": True,
        "checks": {"pdf_pages": pages, "seed_rows": len(compact), "C_controls_per_seed": 5,
                   "exposed_three_class_share_percent_by_new_seed": shares,
                   "contrasts_and_separate_seed_summaries": "PASS", "original_pilot_figures_retained": True},
        "artifacts_sha256": snapshot(output)})
    print(f"PASS: {pages} pages; four new RF seeds and separate pilot; no new fits. {output}")


def verify(output, rf_replay):
    manifest = read_json(output / "manifest.json")
    require(not (output / "verification.json").exists(), "Verification already recorded")
    for name, digest in manifest["inputs_sha256"].items():
        equivalent_text(ROOT / name, digest, manifest["text_inputs_sha256_lf"].get(name))
    for name, digest in manifest["artifacts_sha256"].items():
        require(sha256(output / name) == digest, f"Revised artifact changed: {name}")
    replay = read_json(rf_replay / "manifest.json")
    original = read_json(ANALYSIS / "manifest.json")
    require(replay["campaign_manifest_sha256"] == original["campaign_manifest_sha256"], "Different RF campaign replayed")
    require(replay["checks"]["metric_sets_independently_recomputed"] == 140, "RF replay incomplete")
    for name, digest in original["artifacts_sha256"].items():
        require(sha256(rf_replay / name) == digest, f"RF reanalysis differs: {name}")
    tests = subprocess.run([sys.executable, str(ROOT / "scripts/test_overlap_revision.py")],
                           cwd=ROOT, capture_output=True, text=True)
    require(tests.returncode == 0, f"Revision tests failed: {tests.stdout}{tests.stderr}")
    with tempfile.TemporaryDirectory(prefix="split03-revision-", dir=ROOT / "build") as tmp:
        fresh = Path(tmp) / "paper"
        build(fresh)
        for name, digest in manifest["artifacts_sha256"].items():
            require(sha256(fresh / name) == digest, f"Revised paper replay differs: {name}")
    write_json(output / "verification.json", {
        "status": "PASS", "training_executed": False, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "paper_manifest_sha256": sha256(output / "manifest.json"), "verifier_sha256": sha256(Path(__file__)),
        "rf_reanalysis_manifest_sha256": sha256(rf_replay / "manifest.json"),
        "rf_prediction_checks": replay["checks"], "synthetic_tests": replay["synthetic_tests"],
        "revision_tests": {"exit_code": tests.returncode, "output": tests.stdout + tests.stderr,
                           "source_sha256": sha256(ROOT / "scripts/test_overlap_revision.py")},
        "rf_analysis_rebuilt_byte_identical": list(original["artifacts_sha256"]),
        "paper_rebuilt_byte_identical": list(manifest["artifacts_sha256"]),
        "historical_and_rf_artifacts_unchanged": True})
    print("PASS: independent RF reanalysis and revised paper replay; no new fits.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REVISION / "results")
    parser.add_argument("--verify-rf-replay", type=Path)
    args = parser.parse_args()
    if args.verify_rf_replay:
        verify(args.output.resolve(), args.verify_rf_replay.resolve())
    else:
        build(args.output)
