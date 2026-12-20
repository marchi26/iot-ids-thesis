# RF model-seed robustness on the fixed TON_IoT test

## Scope and execution

The supervisor approved this check on 1 December 2026 ([Trello](https://trello.com/c/iIwsJen1#comment-6b0f4099932519cb5c345636)).
The four new seeds are 1601, 1607, 1609 and 1613. All 56 fits completed: seven diagnostic fits and seven full-pool refits per seed, using A, B and all five C controls. RF parameters, preprocessing and saved row order are unchanged except for the model seed. The 28 new test prediction files and 28 diagnostic files are stored separately from the original pilot. No LR fit, tuning, random/group-disjoint comparison or new bootstrap was run.

Only refit test predictions enter the following comparisons. Diagnostic results are retained separately in the full metric tables and were not used for selection. The fixed test contains 42,209 rows; 6,963 are exposed to A and 35,246 are not. Exposure is not recomputed separately for B or C.

## Four new seeds

| Seed | Subset | A Macro-F1 | B Macro-F1 | Mean C | B-A (pp) | B-mean(C) (pp) |
|---|---|---|---|---|---|---|
| 1601 | all | 0.964700 | 0.962116 | 0.964701 | -0.2584 | -0.2585 |
| 1601 | exposed | 0.986862 | 0.816620 | 0.982531 | -17.0242 | -16.5911 |
| 1601 | non_exposed | 0.962107 | 0.960820 | 0.962098 | -0.1287 | -0.1278 |
| 1607 | all | 0.963911 | 0.964282 | 0.963937 | +0.0371 | +0.0346 |
| 1607 | exposed | 0.979875 | 0.816620 | 0.981171 | -16.3254 | -16.4550 |
| 1607 | non_exposed | 0.961289 | 0.963075 | 0.961303 | +0.1786 | +0.1772 |
| 1609 | all | 0.964702 | 0.963922 | 0.964702 | -0.0780 | -0.0780 |
| 1609 | exposed | 0.986862 | 0.816620 | 0.981171 | -17.0242 | -16.4550 |
| 1609 | non_exposed | 0.962106 | 0.962755 | 0.962092 | +0.0649 | +0.0663 |
| 1613 | all | 0.964044 | 0.963896 | 0.963953 | -0.0148 | -0.0057 |
| 1613 | exposed | 0.979875 | 0.816620 | 0.982531 | -16.3254 | -16.5911 |
| 1613 | non_exposed | 0.961413 | 0.962641 | 0.961353 | +0.1228 | +0.1288 |

## Historical pilot, not retrained

| Seed | Subset | A Macro-F1 | B Macro-F1 | Mean C | B-A (pp) | B-mean(C) (pp) |
|---|---|---|---|---|---|---|
| 1103 | all | 0.962845 | 0.963291 | 0.964069 | +0.0446 | -0.0777 |
| 1103 | exposed | 0.986862 | 0.816620 | 0.981133 | -17.0242 | -16.4513 |
| 1103 | non_exposed | 0.960203 | 0.962082 | 0.961434 | +0.1879 | +0.0648 |

## Across-seed summaries

| Seeds | Subset | Contrast | Mean (pp) | Sample SD (pp) | Min (pp) | Max (pp) | Negative/zero/positive |
|---|---|---|---|---|---|---|---|
| new_seeds_only | all | B_minus_A | -0.0785 | 0.1289 | -0.2584 | +0.0371 | 3/0/1 |
| new_seeds_only | all | B_minus_mean_C | -0.0769 | 0.1297 | -0.2585 | +0.0346 | 3/0/1 |
| new_seeds_only | exposed | B_minus_A | -16.6748 | 0.4034 | -17.0242 | -16.3254 | 4/0/0 |
| new_seeds_only | exposed | B_minus_mean_C | -16.5231 | 0.0785 | -16.5911 | -16.4550 | 4/0/0 |
| new_seeds_only | non_exposed | B_minus_A | +0.0594 | 0.1337 | -0.1287 | +0.1786 | 1/0/3 |
| new_seeds_only | non_exposed | B_minus_mean_C | +0.0611 | 0.1339 | -0.1278 | +0.1772 | 1/0/3 |
| including_pilot | all | B_minus_A | -0.0539 | 0.1244 | -0.2584 | +0.0446 | 3/0/2 |
| including_pilot | all | B_minus_mean_C | -0.0771 | 0.1123 | -0.2585 | +0.0346 | 4/0/1 |
| including_pilot | exposed | B_minus_A | -16.7447 | 0.3827 | -17.0242 | -16.3254 | 5/0/0 |
| including_pilot | exposed | B_minus_mean_C | -16.5087 | 0.0752 | -16.5911 | -16.4513 | 5/0/0 |
| including_pilot | non_exposed | B_minus_A | +0.0851 | 0.1293 | -0.1287 | +0.1879 | 1/0/4 |
| including_pilot | non_exposed | B_minus_mean_C | +0.0619 | 0.1159 | -0.1278 | +0.1772 | 1/0/4 |

These are descriptive means, sample standard deviations and ranges, not confidence intervals. The four-seed summary excludes the pilot observation that motivated the check. The five-seed summary includes it explicitly. A mean across controls or seeds is a mean of metrics, not an ensemble of predictions. Complete B-minus-each-C comparisons, secondary metrics and operational false-alarm/missed-attack counts are in `contrasts.csv`.

## Reading the result

Both exposed-subgroup contrasts are negative for all four new seeds. This describes sensitivity to the tested RF seeds on one fixed sample; it is not a significance test or an independent replication on new data. Small or sign-changing global differences must be reported alongside local differences, not treated as equivalence or hidden by averaging.

`class_contrasts.csv` retains precision, recall, F1, TP/FP/FN and row/group support for all ten classes. `class_decomposition.csv` reports signed absolute contributions and their net denominator; ratios are not clipped and are not described as shares of a decrease when the net change is positive. The injection/ddos/mitm pattern was identified in the pilot, not selected anew here. Their exposed supports remain 10/7, 5/5 and 2/2 rows/groups. Paired A-to-B and A-to-each-C transitions are in `error_transitions.csv` and `prediction_transitions.csv`. Group counts across classes or transition categories must not be added as independent units.

The frozen test, scarce rare-class support, conflicting labels and B's diagnostic use of test feature groups limit the interpretation. C matches training-pool removal counts by class, not every distributional difference. Model seeds do not create independent datasets; the seed-by-control comparisons are not independent samples. Historical bootstrap intervals are not replaced or combined with seed dispersion.

## Runtime and verification

New model fitting: 1926.64 seconds. Complete per-fit cycles: 2131.67 seconds. Campaign elapsed time including preflight: 2180.89 seconds. All fits ran sequentially with one native thread and RF `n_jobs=1`; machine load and peak memory were not measured. No warnings were recorded. Downstream analysis time is separate from campaign time.

Every saved prediction file was checked against frozen row/group IDs, labels, exposure and probability argmax. Metrics were independently recomputed with scikit-learn, class supports and confusion matrices checked, and preprocessing identities compared with the historical pilot for each configuration/phase. The pilot and partition artifacts remain unchanged. `manifest.json` identifies sources, inputs, checks and output hashes. Results are derived only from saved executed fits.
