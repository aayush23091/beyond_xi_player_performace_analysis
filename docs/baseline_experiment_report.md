# Baseline batting-runs experiment report

**Run date:** 2026-12-04  
**Target:** observed individual batter runs in a regulation innings.  
**Inputs:** the existing format-specific Parquet feature datasets; no input data was modified.

## Design and leakage controls

The experiment uses the repository's `chronological_split` utility independently for Test, ODI and T20I, with its documented 70%/15%/15% whole-match allocation (fractions are by match count). Matches are sorted by match-start date and deterministic match ID. No random splitting is used and complete matches stay together. The test period is the latest chronological partition shown below.

Predictions are point-in-time historical features only: `career_average_before`, `runs_mean_last_5`, and `runs_mean_last_10`. The script never reads `target_runs` when generating predictions. A missing historical feature produces a null prediction; the row remains in saved outputs and the coverage denominator. Metrics use only rows with both observed target and baseline estimate. No preprocessing or parameters are fitted.

Scoring bands use training-target terciles independently per format, calculated with linear interpolation: low is at or below training P33, medium is above P33 and at or below P67, and high is above P67. History strata use `prior_format_innings >= 10` (extensive) versus `< 10` (limited). Chronological periods are calendar years within the test partition. MAE/RMSE/R² are calculated on the available predictions of each cohort; R² is null if it is undefined.

## Dataset and split sizes

| Format | Partition | Matches | Rows | First date | Last date |
| --- | --- | --- | --- | --- | --- |
| TEST | train | 634 | 23148 | 2001-12-19 | 2019-10-10 |
| TEST | validation | 136 | 4931 | 2019-10-19 | 2023-04-24 |
| TEST | test | 136 | 5186 | 2023-06-01 | 2026-11-27 |
| ODI | train | 1838 | 32079 | 2002-06-27 | 2019-08-14 |
| ODI | validation | 394 | 7147 | 2019-08-15 | 2023-08-30 |
| ODI | test | 395 | 7164 | 2023-08-31 | 2026-12-01 |
| T20I | train | 2562 | 41593 | 2005-02-17 | 2024-12-15 |
| T20I | validation | 549 | 8879 | 2024-12-16 | 2025-12-29 |
| T20I | test | 549 | 8959 | 2026-01-07 | 2026-12-02 |

## Format-level summary

| Format | Input rows | Matches | Test rows | Test first date | Test last date | Best paired-MAE baseline | Paired MAE | Recent form improves over career |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TEST | 33265 | 906 | 5186 | 2023-06-01 | 2026-11-27 | rolling_10_mean | 23.035 | Yes |
| ODI | 46390 | 2627 | 7164 | 2023-08-31 | 2026-12-01 | rolling_10_mean | 20.874 | Yes |
| T20I | 59431 | 3660 | 8959 | 2026-01-07 | 2026-12-02 | rolling_10_mean | 14.116 | Yes |

## Overall held-out test results

| Format | Baseline | Evaluated | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 4925 | 94.97% | 23.771 | 33.940 | 0.003 |
| TEST | rolling_5_mean | 4538 | 87.50% | 23.816 | 35.646 | -0.093 |
| TEST | rolling_10_mean | 4115 | 79.35% | 23.035 | 34.100 | 0.012 |
| ODI | career_mean | 6787 | 94.74% | 21.289 | 28.218 | 0.013 |
| ODI | rolling_5_mean | 5971 | 83.35% | 21.224 | 29.286 | -0.033 |
| ODI | rolling_10_mean | 5124 | 71.52% | 20.874 | 28.527 | 0.060 |
| T20I | career_mean | 8328 | 92.96% | 14.359 | 19.783 | -0.029 |
| T20I | rolling_5_mean | 7103 | 79.28% | 13.919 | 19.797 | 0.003 |
| T20I | rolling_10_mean | 5788 | 64.61% | 14.116 | 19.717 | 0.066 |

The table above scores each baseline wherever its feature is available. To compare errors on the same players/innings, the following table restricts evaluation to rows where all three historical features are available.

| Format | Baseline | Common evaluated | Common coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 4115 | 100.00% | 23.821 | 33.588 | 0.042 |
| TEST | rolling_5_mean | 4115 | 100.00% | 24.153 | 35.994 | -0.101 |
| TEST | rolling_10_mean | 4115 | 100.00% | 23.035 | 34.100 | 0.012 |
| ODI | career_mean | 5124 | 100.00% | 21.799 | 28.359 | 0.071 |
| ODI | rolling_5_mean | 5124 | 100.00% | 21.793 | 29.973 | -0.038 |
| ODI | rolling_10_mean | 5124 | 100.00% | 20.874 | 28.527 | 0.060 |
| T20I | career_mean | 5788 | 100.00% | 15.144 | 19.988 | 0.040 |
| T20I | rolling_5_mean | 5788 | 100.00% | 14.689 | 20.593 | -0.019 |
| T20I | rolling_10_mean | 5788 | 100.00% | 14.116 | 19.717 | 0.066 |

![Test-set MAE comparison on common-coverage rows](../data/processed/model_experiments/baselines/baseline_mae_comparison.svg)

## Test performance by scoring band

| Format | Training-derived band | Baseline | Rows | Coverage | MAE | RMSE |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | low_scoring | career_mean | 1824 | 93.80% | 22.525 | 27.743 |
| TEST | low_scoring | rolling_5_mean | 1824 | 86.35% | 19.346 | 26.293 |
| TEST | low_scoring | rolling_10_mean | 1824 | 77.14% | 19.330 | 24.705 |
| TEST | medium_scoring | career_mean | 1780 | 95.39% | 17.386 | 22.121 |
| TEST | medium_scoring | rolling_5_mean | 1780 | 87.53% | 16.344 | 23.187 |
| TEST | medium_scoring | rolling_10_mean | 1780 | 78.65% | 15.467 | 20.445 |
| TEST | high_scoring | career_mean | 1582 | 95.83% | 32.328 | 48.225 |
| TEST | high_scoring | rolling_5_mean | 1582 | 88.81% | 37.112 | 52.278 |
| TEST | high_scoring | rolling_10_mean | 1582 | 82.68% | 35.120 | 50.539 |
| ODI | low_scoring | career_mean | 2427 | 92.67% | 21.526 | 25.913 |
| ODI | low_scoring | rolling_5_mean | 2427 | 79.19% | 18.741 | 24.758 |
| ODI | low_scoring | rolling_10_mean | 2427 | 65.51% | 19.341 | 24.013 |
| ODI | medium_scoring | career_mean | 2421 | 94.47% | 15.893 | 20.267 |
| ODI | medium_scoring | rolling_5_mean | 2421 | 83.27% | 14.167 | 18.837 |
| ODI | medium_scoring | rolling_10_mean | 2421 | 71.46% | 13.626 | 17.644 |
| ODI | high_scoring | career_mean | 2316 | 97.19% | 26.534 | 36.230 |
| ODI | high_scoring | rolling_5_mean | 2316 | 87.78% | 30.570 | 39.845 |
| ODI | high_scoring | rolling_10_mean | 2316 | 77.89% | 29.176 | 38.789 |
| T20I | low_scoring | career_mean | 3275 | 89.80% | 13.908 | 17.491 |
| T20I | low_scoring | rolling_5_mean | 3275 | 73.53% | 11.648 | 15.523 |
| T20I | low_scoring | rolling_10_mean | 3275 | 54.93% | 12.802 | 15.796 |
| T20I | medium_scoring | career_mean | 2912 | 93.34% | 10.843 | 14.685 |
| T20I | medium_scoring | rolling_5_mean | 2912 | 79.22% | 9.318 | 12.803 |
| T20I | medium_scoring | rolling_10_mean | 2912 | 65.42% | 9.176 | 12.008 |
| T20I | high_scoring | career_mean | 2772 | 96.28% | 18.437 | 25.777 |
| T20I | high_scoring | rolling_5_mean | 2772 | 86.15% | 20.653 | 27.647 |
| T20I | high_scoring | rolling_10_mean | 2772 | 75.18% | 19.766 | 27.066 |

## Test performance by prior-history depth

| Format | History cohort | Baseline | Rows | Coverage | MAE | RMSE |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | extensive_history_ge_10 | career_mean | 4115 | 100.00% | 23.821 | 33.588 |
| TEST | extensive_history_ge_10 | rolling_5_mean | 4115 | 100.00% | 24.153 | 35.994 |
| TEST | extensive_history_ge_10 | rolling_10_mean | 4115 | 100.00% | 23.035 | 34.100 |
| TEST | limited_history_lt_10 | career_mean | 1071 | 75.63% | 23.517 | 35.677 |
| TEST | limited_history_lt_10 | rolling_5_mean | 1071 | 39.50% | 20.542 | 32.064 |
| TEST | limited_history_lt_10 | rolling_10_mean | 1071 | 0.00% | — | — |
| ODI | extensive_history_ge_10 | career_mean | 5124 | 100.00% | 21.799 | 28.359 |
| ODI | extensive_history_ge_10 | rolling_5_mean | 5124 | 100.00% | 21.793 | 29.973 |
| ODI | extensive_history_ge_10 | rolling_10_mean | 5124 | 100.00% | 20.874 | 28.527 |
| ODI | limited_history_lt_10 | career_mean | 2040 | 81.52% | 19.716 | 27.780 |
| ODI | limited_history_lt_10 | rolling_5_mean | 2040 | 41.52% | 17.783 | 24.727 |
| ODI | limited_history_lt_10 | rolling_10_mean | 2040 | 0.00% | — | — |
| T20I | extensive_history_ge_10 | career_mean | 5788 | 100.00% | 15.144 | 19.988 |
| T20I | extensive_history_ge_10 | rolling_5_mean | 5788 | 100.00% | 14.689 | 20.593 |
| T20I | extensive_history_ge_10 | rolling_10_mean | 5788 | 100.00% | 14.116 | 19.717 |
| T20I | limited_history_lt_10 | career_mean | 3171 | 80.10% | 12.571 | 19.308 |
| T20I | limited_history_lt_10 | rolling_5_mean | 3171 | 41.47% | 10.528 | 15.819 |
| T20I | limited_history_lt_10 | rolling_10_mean | 3171 | 0.00% | — | — |

## Test performance by chronological year

| Format | Test year | Baseline | Rows | Coverage | MAE | RMSE |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | 2023 | career_mean | 602 | 95.85% | 24.007 | 33.909 |
| TEST | 2023 | rolling_5_mean | 602 | 92.19% | 24.564 | 36.224 |
| TEST | 2023 | rolling_10_mean | 602 | 85.55% | 23.610 | 34.536 |
| TEST | 2024 | career_mean | 1964 | 95.26% | 23.537 | 32.612 |
| TEST | 2024 | rolling_5_mean | 1964 | 87.37% | 22.856 | 33.797 |
| TEST | 2024 | rolling_10_mean | 1964 | 78.05% | 22.045 | 31.941 |
| TEST | 2025 | career_mean | 1510 | 94.77% | 23.830 | 35.228 |
| TEST | 2025 | rolling_5_mean | 1510 | 86.23% | 24.835 | 38.192 |
| TEST | 2025 | rolling_10_mean | 1510 | 77.55% | 24.365 | 37.565 |
| TEST | 2026 | career_mean | 1110 | 94.23% | 23.978 | 34.489 |
| TEST | 2026 | rolling_5_mean | 1110 | 86.94% | 23.718 | 34.950 |
| TEST | 2026 | rolling_10_mean | 1110 | 80.72% | 22.659 | 32.633 |
| ODI | 2023 | career_mean | 1391 | 97.05% | 22.233 | 29.254 |
| ODI | 2023 | rolling_5_mean | 1391 | 90.29% | 22.279 | 30.670 |
| ODI | 2023 | rolling_10_mean | 1391 | 81.09% | 22.455 | 30.280 |
| ODI | 2024 | career_mean | 1552 | 92.85% | 20.773 | 27.162 |
| ODI | 2024 | rolling_5_mean | 1552 | 78.16% | 19.339 | 26.303 |
| ODI | 2024 | rolling_10_mean | 1552 | 65.34% | 19.045 | 25.478 |
| ODI | 2025 | career_mean | 2005 | 94.21% | 21.183 | 28.014 |
| ODI | 2025 | rolling_5_mean | 2005 | 83.44% | 21.293 | 29.261 |
| ODI | 2025 | rolling_10_mean | 2005 | 72.22% | 21.063 | 28.579 |
| ODI | 2026 | career_mean | 2216 | 95.08% | 21.132 | 28.432 |
| ODI | 2026 | rolling_5_mean | 2216 | 82.54% | 21.687 | 30.199 |
| ODI | 2026 | rolling_10_mean | 2216 | 69.22% | 20.742 | 29.051 |
| T20I | 2026 | career_mean | 8959 | 92.96% | 14.359 | 19.783 |
| T20I | 2026 | rolling_5_mean | 8959 | 79.28% | 13.919 | 19.797 |
| T20I | 2026 | rolling_10_mean | 8959 | 64.61% | 14.116 | 19.717 |

## Interpretation and limitations

The smallest test MAE identifies the best of these three baselines for a format; it is a descriptive comparison, not a significance test. Recent-form improvement is assessed by whether either rolling mean has lower test MAE than the career mean. Cross-format comparisons are descriptive because target distributions, match populations, and evaluation periods differ. The evaluation does not establish statistical significance.

These are observed-score predictions, not full-opportunity projections: interrupted/no-result innings are retained as labeled by the feature dataset, which cannot reliably identify per-innings censoring. Match-start dates have no within-day start time, so same-date ordering is a deterministic tie-break. Point-in-time feature histories use the strict completed-match cutoff documented in the feature reports.

Reproduce with `python -m baseline_experiments`. Outputs are stored in `data/processed/model_experiments/baselines/`; the comparison summary is in [baseline_model_comparison.md](./baseline_model_comparison.md).
