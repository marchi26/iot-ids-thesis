# SPLIT-03: fixed-test overlap case study

English working paper for supervisor review, prepared from the approved SPLIT-02 pilot and subsequent descriptive error analysis. No additional models are trained. Historical research artifacts and the deposited thesis are not edited.

## Read the submission

- [Six-page paper (PDF)](results/paper.pdf) and [editable Markdown](results/paper.md).
- [RF robustness proposal](results/robustness_protocol.md), pending approval; not an executed experiment.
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

## Rebuild without overwriting the submission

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

Figure intervals remain conditional on the original models and test; C-control spread is not a confidence interval. The rare-class decomposition is explicitly subsequent descriptive analysis. No new random/group-disjoint experiment, publication submission or approval is implied. Deliver this package through a new Draft PR after review; creating commits, pushing and posting to Trello are separate actions.
