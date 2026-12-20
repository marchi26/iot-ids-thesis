# SPLIT-03: fixed-test overlap case study

English manuscript based on the approved SPLIT-02 pilot, its descriptive error analysis and the completed 56-fit RF seed check. The revision integrates existing results without new training. Historical research artifacts and the deposited thesis are unchanged.

## Current submission: 11 December 2026

- [Revised six-page paper (PDF)](revision/results/paper.pdf) and [editable Markdown](revision/results/paper.md).
- [RF seed comparison table](revision/results/rf_seed_comparisons.csv): four new seeds, with pilot seed 1103 shown separately.
- [Revision manifest](revision/results/manifest.json) and [verification record](revision/results/verification.json).
- [Completed RF campaign and analysis](rf_robustness/README.md).

Table 2 and section 7 integrate the completed RF check. All seeds share the same fixed test; their variation is not independent test replication. The new-seed summaries are separate from summaries including the pilot. The original paper figures and pilot tables are retained without changing their values.

## Historical first submission

- [Six-page paper (PDF)](results/paper.pdf) and [editable Markdown](results/paper.md).
- [Original RF robustness proposal](results/robustness_protocol.md), preserved as submitted. The subsequent approved 56 fits are now complete; this historical proposal is not the current execution status.
- [Summary table](results/summary_table.csv), retaining all five C controls.
- [Figure 1](results/figure_1_contrasts.png) and [Figure 2](results/figure_2_class_contributions.png).
- [Build manifest](results/manifest.json) and [verification record](results/verification.json).
- [Literature update](literature_update.md), supplementing the unchanged six-study matrix.

The base is merge commit `41e07533f600a2e2f2a15ac6126ee8f64d9eea95`. A later delivery commit is not yet assigned by the build. The manifest records the actual execution commit, working-tree state, source hashes and package versions; it must not be relabelled retroactively as a clean committed execution.

## Environment

Use Python 3.11.9, as in the completed pilot. From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r research/ton_iot_audit/requirements.txt -r research/ton_iot_overlap_paper/requirements.txt
```

Linux/macOS:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r research/ton_iot_audit/requirements.txt -r research/ton_iot_overlap_paper/requirements.txt
```

The commands below use `python` from that environment. Activation is optional if its full executable path is used. The raw dataset and model files are not needed to regenerate this paper: the recorded predictions and result CSVs are its inputs.

## Rebuild the current revision without new fits

```text
python scripts/test_overlap_revision.py
python scripts/analyze_rf_robustness.py --output build/split03-rf-reanalysis
python scripts/build_overlap_revision.py --output build/split03-revised-paper
python scripts/build_overlap_revision.py --output build/split03-revised-paper --verify-rf-replay build/split03-rf-reanalysis
```

Use fresh output directories. Reanalysis recalculates 140 saved metric sets for 70 RF fits (56 new and 14 pilot) from saved predictions; it does not train models. The revision verifier compares all RF analysis outputs with the delivered analysis, checks contrasts and separate seed summaries, runs the five revision tests and rebuilds the revised paper byte for byte in the recorded environment. Edit `revision/paper.template.md` to revise the current manuscript. Its compact RF table is derived from the verified analysis CSVs, not entered manually.

The revision has its own output directory because the campaign manifest protects the first paper's artifacts. Their historical hashes and execution provenance are preserved. The new manifest records the actual execution commit and uncommitted changes present during generation; the later delivery commit does not replace that execution SHA.

## Rebuild the historical first submission

```text
python scripts/test_overlap_paper.py
python scripts/build_overlap_paper.py --output build/split03-reproduction
python scripts/verify_overlap_paper.py --directory build/split03-reproduction
```

Choose a fresh output directory on another run. The builder refuses an existing output directory and refuses destinations inside the historical research folders. With no `--output`, it creates `research/ton_iot_overlap_paper/results` only if that directory does not exist. Edit the two `*.template.md` sources, not the generated copies. The small template fields insert values calculated from the input CSVs; unresolved fields stop the build.

The verifier recomputes all 56 saved pilot metric sets from predictions, checks the saved bootstrap analysis using the existing verifier, reruns the error analysis in a temporary directory, and builds the paper again. The regenerated four error-analysis files and nine paper artifacts must match byte for byte in the recorded environment. Timestamps and working-tree state in new manifests naturally differ. LF/CRLF-only changes are accepted for declared text inputs and historical documentation; other source changes fail. CSV, PDF and image bytes are checked exactly. Cross-platform rendering can change PDF/image bytes even when numeric outputs agree; the recorded same-environment replay is not a claim of platform-independent font rendering. No script in this package launches the pilot runner or calls model fitting.

## Output provenance

| New artifact | Existing input and operation |
|---|---|
| summary_table.csv | pilot/results/metrics.csv, refit/all rows; normal-vs-attack counts checked against class_changes.csv |
| contrast_plot_data.csv; figure_1_contrasts.png | pilot/results/analysis/paired_comparisons.csv; saved intervals and estimates, checked against metrics.csv |
| class_contribution_plot_data.csv; figure_2_class_contributions.png | error_analysis/results/class_changes.csv; all ten exposed RF classes, B-A and each C-A, checked against Macro-F1 differences |
| rf_cost_projection.csv | pilot/results/timings.csv; 14 measured RF fit cycles scaled by four proposed additional seeds |
| paper.md; paper.pdf | paper.template.md plus derived numbers, table and two figures |
| robustness_protocol.md | robustness.template.md plus measured timing projection; proposed work only |
| manifest.json; verification.json | execution provenance, input/output hashes, checks and actual test outputs |

Figure intervals remain conditional on the original models and test; C-control spread is not a confidence interval. The rare-class decomposition is explicitly subsequent descriptive analysis. No random/group-disjoint experiment, publication submission or approval is implied. The current revision updates Draft PR #2; the historical proposal and outputs remain available for provenance.
