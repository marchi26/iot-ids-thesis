# RF model-seed robustness: proposal for approval

Status: proposed only. No new fits have been executed. This experiment is separate from the completed SPLIT-02 pilot and from regenerating the paper's figures.

## Question and hypothesis

Does the exposed-subgroup RF Macro-F1 decrease under B persist across model initialisation/bootstrap seeds, compared both with A and with all five C controls? The directional expectation comes from the already observed pilot. This is a follow-up sensitivity check on the same test, not a prospective independent confirmation or a discovery of the rare-class pattern.

## Frozen design

- Baseline: main `41e07533f600a2e2f2a15ac6126ee8f64d9eea95` and the existing partition, pilot and error-analysis manifests.
- Existing model seed: 1103. Proposed additional seeds: {{new_seeds}}, chosen before this follow-up is run. No replacement seeds based on results.
- Keep the exact row order, feature groups, test and exposed/non-exposed membership, A, B, C_601, C_701, C_809, C_907 and C_1009.
- RF parameters unchanged: 200 trees, unlimited depth, min_samples_leaf=1, n_jobs=1, class_weight=None and all other saved defaults. Change only random_state. Preserve the pinned environment and single-thread numeric libraries.
- Repeat the same diagnostic and full-pool refit phases, with a fresh preprocessor for each fit and no selection based on validation or test. Do not alter feature roles, imputation, encoding, scaling, labels or conflicting groups.
- Do not repeat LR, tune hyperparameters, alter thresholds, use SMOTE, change splits or run random/group-disjoint comparisons.

## Execution count and cost projection

For each additional seed: seven diagnostic fits and seven full-pool refits. Four additional seeds require **{{new_fit_count}} new fits**. Together with the 14 existing RF fits at seed 1103, the sensitivity study would contain 70 RF fits. The four new seeds supply 28 new test prediction files; diagnostic predictions remain separate. The original 28-fit LR/RF pilot is never overwritten.

The measured original RF total is **{{rf_observed_seconds}} seconds** across 14 complete fit cycles, including preprocessing, evaluation and per-fit work recorded by fit_total_seconds. Model fitting alone accounts for {{rf_model_seconds}} seconds. Multiplication by four gives **{{rf_projected_seconds}} seconds ({{rf_projected_minutes}} minutes)**. The phase-specific calculation is in `rf_cost_projection.csv`, directly derived from the saved `timings.csv`.

This is a linear planning projection, not a measured follow-up duration or a guaranteed upper bound. It excludes campaign preflight, downstream bootstrap, verification, writing and review. The machine and load should be recorded; use sequential fits. Stop and report resource failures or convergence warnings without changing parameters or silently retrying with another seed. Peak memory was not measured by the original timing table and is not estimated here.

## Measures fixed before execution

Primary descriptive contrasts: exposed RF Macro-F1 B-A and B-mean(C_601, C_701, C_809, C_907, C_1009), paired within each model seed. Also retain B-each C; do not select the most favourable control. Report every seed individually, mean, sample standard deviation, minimum and maximum across the five model seeds. Repeat the summaries using only the four new seeds, separating the pilot observation that motivated this follow-up.

Secondary outcomes: full and non-exposed Macro-F1, balanced accuracy, operational FP/FN and FPR/FNR; precision, recall, F1, support in rows/groups and paired transitions for all ten classes. Report the injection/ddos/mitm decomposition as a previously identified descriptive pattern, not a new selection. A mean across C or seeds is a mean of metrics, never a prediction ensemble. Do not treat the 25 seed-by-control comparisons as independent datasets or combine their spread with the existing bootstrap into a single confidence interval.

Preserve predictions with row_id, group_id, y_true, y_pred, class probabilities and exposed_to_A, together with preprocessing identities, parameters, seeds, actual times, warnings, package versions and hashes. Recompute metrics from predictions and check identical test identities across every fit. Do not replace the existing intervals; any newly requested bootstrap must be specified separately before execution.

## Interpretation, including weaker findings

Report the sign and magnitude of both primary contrasts for every seed. If both contrasts stay negative for all four new seeds, describe directional consistency under the tested RF seeds on this sample; this is not a significance test or proof of independence. If any changes sign, say explicitly that the pilot direction is not uniform across seeds. Regardless of signs, report how much the mean/range changes from seed 1103; a much smaller decrease weakens the original magnitude claim. Do not drop unfavourable seeds, recast a near-zero effect as equivalence, or choose a new threshold after seeing the results.

For the class contribution share, always report signed absolute contributions as well as their sum. If the net Macro-F1 change is zero, the ratio is undefined; if positive, do not call a ratio a share of a decrease. Values outside 0-100% can occur when class contributions cancel and must not be clipped. Interpret large ratios with their absolute denominator and small supports.

This check measures sensitivity to RF randomness with a fixed sample. It does not establish temporal, device-level or cross-dataset generalisation, repair scarce mitm support, eliminate label conflicts, or remove B's use of test features. The supervisor's approval is required before implementing or running the fit campaign.
