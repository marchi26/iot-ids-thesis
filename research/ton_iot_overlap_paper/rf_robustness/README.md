# RF seed robustness follow-up

Approved in [the supervisor's comment of 1 December 2026](https://trello.com/c/iIwsJen1#comment-6b0f4099932519cb5c345636).
The original [proposal](../results/robustness_protocol.md) and paper remain unchanged as the record reviewed by the supervisor.

## Scope

Four additional RF seeds: **1601, 1607, 1609, 1613**. Each uses the frozen A, B and five C configurations in diagnostic and full-pool refit phases: **56 new fits**. Only RF `random_state` changes. The pilot seed 1103 is reused from saved predictions, never retrained. No tuning, LR training, new bootstrap or random/group-disjoint comparison is included.

Primary comparisons are B-A and B-mean(C), separately for every model seed. All five B-C contrasts are retained. The summaries distinguish the four new seeds from all five including the pilot; no sign or seed is dropped. Averages refer to metrics, not prediction ensembles. The diagnostic validation results are saved but not used to select models or change the approved design.

## Reproduction

Run from the repository root using Python 3.11.9 and the pinned packages in `research/ton_iot_audit/requirements.txt`, with the same ignored `data/raw/train_test_network.csv`. The runner checks the historical package versions, dataset hash, source files and partition manifests before training.

```powershell
.\.venv\Scripts\python.exe scripts/test_rf_robustness.py
.\.venv\Scripts\python.exe scripts/test_rf_robustness_analysis.py
.\.venv\Scripts\python.exe scripts/run_rf_robustness.py
.\.venv\Scripts\python.exe scripts/analyze_rf_robustness.py
```

On Linux/macOS, substitute `.venv/bin/python` for `.\.venv\Scripts\python.exe`. Both runners refuse to overwrite existing output. To reproduce without replacing a delivered run, use fresh destinations:

```powershell
.\.venv\Scripts\python.exe scripts/run_rf_robustness.py --output build/rf_robustness_reproduction
.\.venv\Scripts\python.exe scripts/analyze_rf_robustness.py --directory build/rf_robustness_reproduction --output build/rf_robustness_reanalysis
```

To verify and regenerate only the analysis of the saved run, without any fits:

```powershell
.\.venv\Scripts\python.exe scripts/analyze_rf_robustness.py --output build/rf_robustness_verification
```

`results/manifest.json` records actual execution status, completed fits, environment, timings, source hashes and the working-tree state. A failed or interrupted run is not a completed campaign and cannot generate the final comparison table. Any warning stops execution after preserving that fit; no automatic retry or protocol change is made.

## Outputs

- `results/fits/`: per-fit predictions (`row_id`, `group_id`, true/predicted class, probabilities and test exposure), preprocessing identities, parameters, warnings and measured times. No trained models or raw features are saved.
- `results/preflight.json`, `manifest.json`, `events.jsonl`: input checks, provenance and execution events.
- `analysis/primary_comparisons.csv`: compact Macro-F1 table for each seed and each of the full/exposed/non-exposed test subsets.
- `analysis/contrasts.csv`, `seed_summary.csv`: all B-A, B-mean(C), B-each-C differences and separate four-/five-seed summaries, including positive or zero changes.
- `analysis/metrics.csv`, `per_class_metrics.csv`, `confusion_matrices.csv`: diagnostic and test results, explicitly separated by `phase`; per-class row/group support and error counts.
- `analysis/class_contrasts.csv`, `class_decomposition.csv`: contributions for every class, including the previously observed injection/ddos/mitm pattern, signed ratios and denominator interpretation.
- `analysis/error_transitions.csv`, `prediction_transitions.csv`: paired A-to-B and A-to-each-C changes for all classes/subsets.
- `analysis/timings.csv`, `report.md`, `manifest.json`: actual measured times, a concise reading of executed results, independent metric checks and output hashes.

Rates and F1 use fractions in the complete CSVs. The compact table and contribution columns ending in `_pp` use percentage points. `false_alarms` means normal traffic predicted as attack; `missed_attacks` means attack traffic predicted as normal. Per-class FP/FN instead use one-vs-rest conventions. Class/group counts must not be added as independent units when groups have conflicting labels.

The campaign preserves the deposited thesis, historical audit, SPLIT-02 pilot and submitted paper artifacts. New model seeds measure sensitivity on the same sample, not performance on independent test datasets. Across-seed standard deviations and ranges are descriptive and are not confidence intervals.
