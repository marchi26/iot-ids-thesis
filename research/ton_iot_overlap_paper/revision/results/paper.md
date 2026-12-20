# Stable Aggregate Scores, Uneven Local Effects: A Fixed-Test TON_IoT Study

Samuele Marchitelli | 11 December 2026

## Abstract

Duplicate feature vectors can occur on both sides of an intrusion-detection train/test split, but their presence alone does not quantify their effect on evaluation. We compare multiclass Logistic Regression (LR) and Random Forest (RF) on one fixed TON_IoT test of 42,209 rows: original training pool A, pool B excluding groups represented in the test, and five random-removal controls C matched by removed class counts. The 28-fit pilot shows small aggregate Macro-F1 changes but an exposed RF decrease of 17.0242 percentage points. A subsequently approved 56-fit RF check varies only the model seed. Across four new seeds, full-test B-A ranges from -0.2584 to +0.0371 points, whereas B-A on the 6,963 exposed rows ranges from -17.0242 to -16.3254. All four seeds share the same test: this is training-seed sensitivity, not independent test replication. Small rare-class supports limit interpretation. Aggregate stability can conceal local changes; the evidence does not establish universal score inflation or deployment performance.

## 1. Research question and contribution

An IDS comparison needs more than a ranking by one aggregate score. Removing training rows can alter the learned boundary through sample size, class composition and feature distribution at the same time. Replacing the test split adds another difference: the systems are no longer being evaluated on the same cases. Our question is therefore specific: when the test is held fixed, what changes after removing training groups shared with that test, and how does this compare with removing the same number of rows per class at random?

We contribute a reproducible case study rather than a new classifier. The design combines a fixed test, five size-and-label-matched controls, paired predictions, group-aware uncertainty estimates, and true-class support reported in both rows and groups. We separate the planned pilot contrasts from a later descriptive investigation of error transitions. The latter explains an observed pattern; it is not an independently specified confirmatory test.

## 2. Related work

Li et al. [1] compare feature selection and extraction on TON_IoT after deduplication. Abdessamad and Tazi [2] examine random and temporal evaluation; temporal tests differ in both observations and, for the global split, available attack classes. These studies motivate attention to representation and partitioning, but their metric values are not directly comparable with our fixed representation and fixed test.

AlMahadin's preprint [3] is a close precedent for auditing TON_IoT redundancy and configuration fingerprints. Its 39-feature text-based grouping, removal of conflicting vectors and changed corpora differ from our parsed 32-feature groups, retained conflicts and matched-removal controls. We make no claim that discovering duplicates is novel. Arp et al. [4] discuss evaluation pitfalls in security ML; TESSERACT [5] constrains spatial and temporal bias in malware evaluation. Engelen et al. [6] show how flow construction and annotation issues affect CICIDS2017. These are methodological precedents, not evidence that our label conflicts are annotation errors.

<!-- pagebreak -->

## 2. Related work (continued)

Nouman et al. [7] diagnose a calibration-granularity mismatch in a TCN anomaly detector. They also investigate noise-perturbed duplicate clusters, use a cluster-aware BoT-IoT split and check cluster-bootstrap sensitivity. Their task is binary, cross-dataset anomaly detection; our intervention is supervised multiclass training-pool removal with an unchanged TON_IoT test and five matched controls. The common lesson is that a plausible explanation needs controls. Our local rare-class decomposition addresses a different question, without establishing priority over all previous work.

## 3. Data and controlled comparison

The frozen CSV contains 211,043 rows and 44 columns. Its SHA-256 is recorded in the companion manifest and inherited from the audit; we do not substitute another TON_IoT download. The multiclass test contains 42,209 rows: 10,000 normal, 209 mitm and 4,000 for each of the other eight classes. The split was reconstructed from the recorded procedure and dataset, rather than recovered from row indices saved during the thesis. This distinction is preserved throughout the audit trail.

Groups are exact equality classes of the 32 parsed baseline input columns, with missing values treated equally within a column. Neither targets, IP addresses nor technical row identifiers define a group; no rounding, scaling or one-hot encoding precedes grouping. Ports are retained. A group is not necessarily a device, session or independent capture. Conflicting labels within a feature group are retained. The preprocessing roles are frozen, including the existing dual numeric/categorical treatment of dns_qtype, dns_rcode and http_status_code, so an unrelated representation change cannot enter this comparison.

Pool A has 168,834 rows. Pool B excludes every row whose group occurs anywhere in the fixed test, removing 16,332 rows and leaving 152,502. Each C pool removes exactly the same per-class counts at random from A, using removal seeds 601, 701, 809, 907 and 1009. C does not require eliminating all shared groups. Thus B versus C controls sample size and label counts, but not feature distributions or every consequence of the removal mechanism.

For each pool, the first fold of StratifiedGroupKFold with five folds, shuffling and seed 1201 supplies an internal validation partition. Each model is fitted once on the internal training partition for diagnosis and once on the complete pool for final evaluation. Seven pools times two models times two phases give 28 completed pilot fits. No parameter or model was selected from validation or test outcomes. The full-pool refit is necessary because per-class matching holds for the pools, not necessarily their internal training subsets.

LR uses C=1, lbfgs and max_iter=3000. RF uses 200 trees, unlimited depth, min_samples_leaf=1 and n_jobs=1. The pilot model seed is 1103; no class weighting, SMOTE or tuning is applied. Numeric median imputation and standardisation, categorical most-frequent imputation and one-hot encoding are fitted only on the rows available to each fit. Unknown evaluation categories are ignored. Numerical libraries use one thread. No convergence warnings were recorded in the completed pilot.

The exposed test subgroup comprises 6,963 rows whose group occurs in A; the remaining 35,246 are non-exposed. This membership is held fixed for B and every C. B explicitly uses test features to define a diagnostic intervention. It is not a blind deployment estimate or a recommended test-informed training procedure.

<!-- pagebreak -->

## 4. Planned evaluation and aggregate results

Macro-F1 is the arithmetic mean of ten one-versus-rest class F1 scores. Balanced accuracy averages class recalls. Operational FPR is the fraction of normal rows predicted as any attack; FNR is the fraction of attack rows predicted as normal. Confusions between two attack classes affect multiclass scores but are not operational false negatives under this definition. All reported test metrics concern refits; internal diagnostic results remain separate in the saved artifacts.

Table 1. Original pilot: fixed-test results from the 14 saved refits at model seed 1103. Rates are proportions. FP/FN are operational false alarms/missed attacks, not the one-versus-rest counts for an arbitrary attack class. All five controls are shown individually; they are not an ensemble.

| Model | Pool | Macro-F1 | Bal. acc. | FPR | FNR | FP / FN |
| --- | --- | --- | --- | --- | --- | --- |
| LR | A | 0.7766 | 0.7708 | 0.0814 | 0.0200 | 814 / 644 |
| LR | B | 0.7754 | 0.7764 | 0.1493 | 0.0045 | 1493 / 146 |
| LR | C_601 | 0.7733 | 0.7678 | 0.0811 | 0.0210 | 811 / 677 |
| LR | C_701 | 0.7719 | 0.7665 | 0.0810 | 0.0207 | 810 / 666 |
| LR | C_809 | 0.7721 | 0.7667 | 0.0810 | 0.0207 | 810 / 666 |
| LR | C_907 | 0.7750 | 0.7694 | 0.0811 | 0.0207 | 811 / 666 |
| LR | C_1009 | 0.7731 | 0.7676 | 0.0813 | 0.0209 | 813 / 674 |
| RF | A | 0.9628 | 0.9685 | 0.0024 | 0.0010 | 24 / 33 |
| RF | B | 0.9633 | 0.9681 | 0.0029 | 0.0022 | 29 / 72 |
| RF | C_601 | 0.9640 | 0.9711 | 0.0026 | 0.0009 | 26 / 28 |
| RF | C_701 | 0.9635 | 0.9707 | 0.0024 | 0.0011 | 24 / 35 |
| RF | C_809 | 0.9641 | 0.9712 | 0.0028 | 0.0011 | 28 / 36 |
| RF | C_907 | 0.9653 | 0.9731 | 0.0025 | 0.0011 | 25 / 34 |
| RF | C_1009 | 0.9635 | 0.9702 | 0.0030 | 0.0009 | 30 / 28 |

Overall Macro-F1 changes from 0.776611 to 0.775426 for LR and from 0.962845 to 0.963291 for RF. The paired B-A intervals both include zero. B minus the mean of the five C scores is +0.2368 points for LR and -0.0777 points for RF; those intervals also include zero. This is not evidence of equivalence, and it does not demonstrate uniform aggregate inflation from overlap.

Operational errors tell a different part of the story. LR false alarms rise from 814 to 1493, while missed attacks fall from 644 to 146. The five C controls yield 810-813 false alarms and 666-677 missed attacks. RF false alarms change from 24 to 29, and missed attacks from 33 to 72. These are observed counts on a fixed test, not estimates of operational cost at a real network's prevalence. Their importance depends on the relative costs of missed attacks and false alerts; we have not fitted a cost model or selected an operating point from the test.

<!-- pagebreak -->

## 5. Planned subgroup contrasts and uncertainty

The planned analysis uses 2,000 paired group-bootstrap draws with seed 1301. Within a subgroup, each draw resamples feature groups with replacement and keeps the same sampled groups for every compared model. Percentile intervals are conditional on the fitted models and the available test. They do not include uncertainty from fitting new models or collecting new traffic. Replicates missing any class represented in the original subgroup are counted and excluded without replacement draws: 302 exposed draws are excluded, leaving 1,698; all 2,000 draws are valid for the full and non-exposed tests. Intervals are consequently also conditional on class coverage. No multiple-comparison correction is applied; the intervals are descriptive.

![Paired Macro-F1 contrasts](figure_1_contrasts.png)

Figure 1. Original pilot: planned paired Macro-F1 differences, in percentage points. Bars show the saved 95% group-bootstrap percentile intervals; markers are point estimates. Both panels share the horizontal scale. B-mean C is the difference from the arithmetic mean of five scores, not a prediction ensemble. Valid draws: all 2,000; exposed 1,698; non-exposed 2,000. These intervals are not uncertainty across training seeds or independent datasets.

For exposed RF rows, B-A is -17.0242 points with interval [-26.4506, -10.8351], while B-mean C is -16.4513 with interval [-25.9257, -10.0083]. The corresponding non-exposed B-A estimate is +0.1879 points. LR's exposed B-A estimate is -2.9890, with an interval spanning zero; its non-exposed estimate is +0.3079. Reading only the full-test score would conceal this heterogeneity.

The full-test Macro-F1 is not a row-weighted average of subgroup Macro-F1 values: each class's F1 depends nonlinearly on its own TP, FP and FN counts. A small exposed class can therefore dominate that subgroup's macro-average while having little effect on the full-test class metric. Group-aware resampling addresses repeated feature vectors, not every form of dependence. The 1,652 exposed normal rows, for example, belong to only 74 feature groups, and distinct groups can still originate from correlated traffic.

<!-- pagebreak -->

## 6. Subsequent descriptive classwise analysis

After pilot validation, the analysis was extended to explain classwise changes and paired error transitions using the same saved predictions. This follow-up was not part of the original bootstrap plan. We decompose exposed RF Macro-F1 by dividing each class's F1 change by ten, and compare A-B with A-each C. This decomposition uses only the pilot predictions, without an additional significance test or parameter choice.

![Class contributions and support](figure_2_class_contributions.png)

Figure 2. Original pilot: subsequent descriptive decomposition for exposed RF. Bars are (F1 B - F1 A)/10, expressed in percentage points; coloured ticks show the five separate C-A contributions. The right column reports true-class rows and distinct groups. The contributions sum to the corresponding exposed Macro-F1 contrast. Group counts are not additive across classes when labels conflict, and they do not count independent captures.

Injection, ddos and mitm together contribute -16.6957 points, or 98.07% of the net exposed decrease. Their true-class supports are 10 rows/7 groups, 5/5 and 2/2, respectively. This percentage is an arithmetic decomposition, not a causal fraction or a measure of the number of affected flows. Injection F1 changes from 0.8696 to zero, ddos from 1 to 0.5333, and mitm from 1 to 0.6667.

In paired A-B predictions, ten injection rows change from correct to xss, one ddos row from correct to xss, and one mitm row from correct to ddos. These twelve transitions do not explain the entire F1 change: false positives from other true classes also enter each class's precision and F1. For example, ddos false positives increase from zero to six. For the five C controls, injection loses either zero or two correct rows, whereas exposed ddos and mitm retain their correct predictions. Complete comparisons, including zero-count transitions and the other classes, remain available in the historical CSVs.

<!-- pagebreak -->

## 7. Completed RF seed-sensitivity check

Following approval, 56 RF fits were executed with seeds 1601, 1607, 1609 and 1613: seven frozen pools and two phases per seed. Only random_state changed. All five C controls, parameters, preprocessing and row order were preserved. No tuning or selection used validation/test outcomes. Only full-pool refits enter Table 2; pilot 1103 is reused, not retrained.

Table 2. Macro-F1 differences in percentage points. C denotes the mean of all five control scores, not an ensemble. Four new seeds are shown first; the historical pilot is the final row.

| Seed | Full B-A | Full B-C | Exposed B-A | Exposed B-C | Non-exp. B-A | Non-exp. B-C |
| --- | --- | --- | --- | --- | --- | --- |
| 1601 | -0.2584 | -0.2585 | -17.0242 | -16.5911 | -0.1287 | -0.1278 |
| 1607 | +0.0371 | +0.0346 | -16.3254 | -16.4550 | +0.1786 | +0.1772 |
| 1609 | -0.0780 | -0.0780 | -17.0242 | -16.4550 | +0.0649 | +0.0663 |
| 1613 | -0.0148 | -0.0057 | -16.3254 | -16.5911 | +0.1228 | +0.1288 |
| 1103 | +0.0446 | -0.0777 | -17.0242 | -16.4513 | +0.1879 | +0.0648 |

For the four new seeds, exposed B-A averages -16.6748 points (sample SD 0.4034); B-mean(C) averages -16.5231 (SD 0.0785), with range [-16.5911, -16.4550]. Both contrasts remain negative in all four seeds. Full-test B-A changes sign, as does B-mean(C), ranging [-0.2585, +0.0346]. Including pilot 1103 gives exposed means -16.7447 and -16.5087, respectively; this five-seed summary is distinct from the four new seeds.

Across the four new seeds, injection, ddos and mitm account arithmetically for 98.01-98.07% of the net exposed B-A Macro-F1 decrease, despite supports of only 10, 5 and 2 rows (7, 5 and 2 groups), respectively.

All seeds share the same test and exposed membership. Their dispersion is not a confidence interval or evidence from independent datasets. Retained label conflicts and B's diagnostic use of test features remain limitations. C matches counts, not every distributional difference. No temporal/device generalisation, random/group-disjoint comparison or new bootstrap is claimed.

The companion revision retains pilot figures and includes per-seed tables, verified predictions and hashes. The 56 new fits completed without warnings; measured campaign time including preflight was 36.35 minutes. Updating this manuscript adds no fits and leaves the original paper, pilot and thesis artifacts unchanged.

## References

[1] J. Li, M. S. Othman, H. Chen and L. Mi Yusuf, "Optimizing IoT intrusion detection system: feature selection versus feature extraction in machine learning," Journal of Big Data, 11, 36, 2024. [doi:10.1186/s40537-024-00892-y](https://doi.org/10.1186/s40537-024-00892-y).

[2] M. Abdessamad and E. B. Tazi, "Feature Selection Versus Feature Extraction for IoT Intrusion Detection Under Temporal Evaluation," IJACSA, 17(8), 2026. [Publisher full text](https://thesai.org/Downloads/Volume17No8/Paper_51-Feature_Selection_Versus_Feature_Extraction.pdf).

[3] AlMahadin, "Configuration fingerprints and redundant flows: an evaluation-integrity audit of the ToN-IoT intrusion detection benchmark," SSRN preprint, 2026, record 7484089. [SSRN record](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7484089). Comparison follows the full-text review recorded in the repository's six-study literature matrix; not peer reviewed.

[4] D. Arp et al., "Dos and Don'ts of Machine Learning in Computer Security," 31st USENIX Security Symposium, 2022. [Full text](https://www.usenix.org/system/files/sec22-arp.pdf).

[5] F. Pendlebury, F. Pierazzi, R. Jordaney, J. Kinder and L. Cavallaro, "TESSERACT: Eliminating Experimental Bias in Malware Classification across Space and Time," 28th USENIX Security Symposium, 2019. [Full text](https://www.usenix.org/system/files/sec19-pendlebury.pdf).

[6] G. Engelen, V. Rimmer and W. Joosen, "Troubleshooting an Intrusion Detection Dataset: the CICIDS2017 Case Study," IEEE Security and Privacy Workshops, 2021. [Full text](https://intrusion-detection.distrinet-research.be/WTMC2021/Resources/wtmc2021_Engelen_Troubleshooting.pdf).

[7] M. Nouman, M. Hassanu and R. Ujjan, "Calibration Granularity, Not Contamination: Diagnosing a TCN Anomaly Detector's False Positive Advantage in Cross-Dataset IoT Traffic," Future Internet, 18(9), 447, 2026. [doi:10.3390/fi18090447](https://doi.org/10.3390/fi18090447).
