# Model robustness and reliability report

Robustness metrics are descriptive for each model's saved chronological test partition. Rolling-ten is retained as the primary benchmark. Paired improvements use only observations where rolling-ten is available; full-cohort model errors use every test row. Subgroups are not used to tune models. No significance claim is made because no paired inferential test was run.

The extreme-score cohort is the top 1% of observed test scores and is reported as a diagnostic only; it is not excluded or used for tuning. Player-history bands are fewer than 10, 10–49, and at least 50 prior format innings. Prediction-history depth is also split at 0, 1–4, 5–9, 10–24, and 25+ innings. Score bands use training-set terciles. Opposition/venue availability requires a known current identifier and prior matching history.

## TEST — xgboost

Saved test partition: 2023-06-01 to 2026-11-27; n=5186. The selected model's prediction coverage is 100% because the fitted preprocessing pipeline imputes missing feature values.

### Calendar-year stability

| Year | Rows | Model MAE | Model RMSE | Rolling-10 MAE | Rolling-10 RMSE | Paired MAE improvement % |
| --- | --- | --- | --- | --- | --- | --- |
| 2023 | 602 | 21.338 | 31.689 | 23.610 | 34.536 | 6.45 |
| 2024 | 1964 | 21.716 | 30.780 | 22.045 | 31.941 | -0.86 |
| 2025 | 1510 | 21.865 | 33.049 | 24.365 | 37.565 | 4.28 |
| 2026 | 1110 | 22.815 | 33.376 | 22.659 | 32.633 | 3.10 |

### History, score, and context subgroups

Score bands use the training-target P33/P67 cutoffs (not test-fitted cutoffs). Paired metrics compare model and rolling-ten on exactly the rows where rolling-ten exists; full-cohort model metrics preserve all test observations.

| Group | Rows | Model MAE | Model RMSE | Rolling-10 coverage % | Paired model MAE | Paired baseline MAE | MAE improvement % | RMSE improvement % | Paired R² difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| player_history_limited_lt_10 | 1071 | 19.974 | 29.941 | 0.0 | — | — | — | — | — |
| player_history_moderate_10_49 | 1924 | 20.075 | 30.833 | 100.0 | 20.075 | 20.461 | 1.89 | 4.31 | 0.081 |
| player_history_extensive_ge_50 | 2191 | 24.564 | 34.194 | 100.0 | 24.564 | 25.294 | 2.89 | 4.13 | 0.083 |
| prediction_history_0 | 243 | 19.528 | 26.293 | 0.0 | — | — | — | — | — |
| prediction_history_1-4 | 405 | 20.815 | 31.800 | 0.0 | — | — | — | — | — |
| prediction_history_5-9 | 423 | 19.425 | 30.074 | 0.0 | — | — | — | — | — |
| prediction_history_10-24 | 956 | 18.288 | 27.457 | 100.0 | 18.288 | 18.797 | 2.71 | 4.22 | 0.080 |
| prediction_history_25+ | 3159 | 23.729 | 34.086 | 100.0 | 23.729 | 24.317 | 2.42 | 4.20 | 0.082 |
| actual_score_low | 1824 | 20.177 | 23.643 | 77.1 | 20.600 | 19.330 | -6.57 | 0.58 | 1.639 |
| actual_score_medium | 1780 | 13.370 | 16.797 | 78.7 | 14.594 | 15.467 | 5.64 | 11.89 | 2.780 |
| actual_score_high | 1582 | 33.650 | 49.199 | 82.7 | 32.896 | 35.120 | 6.33 | 3.86 | 0.129 |
| opposition_history_unavailable | 1068 | 21.082 | 32.054 | 43.5 | 21.593 | 22.648 | 4.66 | 4.82 | 0.095 |
| opposition_history_sparse_1_4 | 1537 | 20.247 | 31.113 | 71.2 | 20.659 | 21.005 | 1.64 | 3.88 | 0.071 |
| opposition_history_established_5_plus | 2581 | 23.324 | 32.736 | 99.0 | 23.398 | 23.975 | 2.41 | 4.22 | 0.083 |
| venue_history_unavailable | 2697 | 20.668 | 30.269 | 65.1 | 20.912 | 21.933 | 4.66 | 5.17 | 0.104 |
| venue_history_sparse_1_4 | 1464 | 22.355 | 33.476 | 91.3 | 22.729 | 22.816 | 0.38 | 3.14 | 0.059 |
| venue_history_established_5_plus | 1025 | 24.746 | 34.774 | 99.8 | 24.784 | 25.211 | 1.69 | 4.20 | 0.081 |

### Reliability and errors

- Mean signed error (prediction − actual): 1.408 runs; median signed error: 7.970 runs. Positive means average overprediction.
- Overprediction rate: 67.1%; underprediction rate: 32.9%.
- 95th percentile absolute error: 61.381 runs. Large errors and top-1%-actual observations are retained in `data/processed/model_experiments/explainability/test/large_errors_and_extreme_scores.csv`.
- Top-1%-actual subgroup: 53 rows; MAE 159.319, RMSE 164.538.
- All difficult and extreme-score observations remain in the reported metrics; the error extract is diagnostic only.

## ODI — random_forest

Saved test partition: 2023-08-31 to 2026-12-01; n=7164. The selected model's prediction coverage is 100% because the fitted preprocessing pipeline imputes missing feature values.

### Calendar-year stability

| Year | Rows | Model MAE | Model RMSE | Rolling-10 MAE | Rolling-10 RMSE | Paired MAE improvement % |
| --- | --- | --- | --- | --- | --- | --- |
| 2023 | 1391 | 20.187 | 28.047 | 22.455 | 30.280 | 4.85 |
| 2024 | 1552 | 18.277 | 24.648 | 19.045 | 25.478 | 1.28 |
| 2025 | 2005 | 19.106 | 26.162 | 21.063 | 28.579 | 1.88 |
| 2026 | 2216 | 19.209 | 26.808 | 20.742 | 29.051 | 1.58 |

### History, score, and context subgroups

Score bands use the training-target P33/P67 cutoffs (not test-fitted cutoffs). Paired metrics compare model and rolling-ten on exactly the rows where rolling-ten exists; full-cohort model metrics preserve all test observations.

| Group | Rows | Model MAE | Model RMSE | Rolling-10 coverage % | Paired model MAE | Paired baseline MAE | MAE improvement % | RMSE improvement % | Paired R² difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| player_history_limited_lt_10 | 2040 | 16.133 | 22.916 | 0.0 | — | — | — | — | — |
| player_history_moderate_10_49 | 3345 | 18.146 | 25.225 | 100.0 | 18.146 | 18.680 | 2.86 | 2.76 | 0.050 |
| player_history_extensive_ge_50 | 1779 | 24.571 | 31.829 | 100.0 | 24.571 | 24.999 | 1.71 | 3.08 | 0.061 |
| prediction_history_0 | 276 | 14.196 | 21.428 | 0.0 | — | — | — | — | — |
| prediction_history_1-4 | 917 | 16.379 | 23.288 | 0.0 | — | — | — | — | — |
| prediction_history_5-9 | 847 | 16.497 | 22.979 | 0.0 | — | — | — | — | — |
| prediction_history_10-24 | 1582 | 17.630 | 24.787 | 100.0 | 17.630 | 18.083 | 2.50 | 1.59 | 0.028 |
| prediction_history_25+ | 3542 | 21.603 | 28.902 | 100.0 | 21.603 | 22.121 | 2.34 | 3.33 | 0.063 |
| actual_score_low | 2427 | 18.087 | 20.592 | 65.5 | 20.118 | 19.341 | -4.01 | 4.54 | 12.326 |
| actual_score_medium | 2421 | 10.663 | 13.189 | 71.5 | 12.289 | 13.626 | 9.81 | 16.35 | 2.983 |
| actual_score_high | 2316 | 29.192 | 39.161 | 77.9 | 28.361 | 29.176 | 2.79 | -0.07 | -0.003 |
| opposition_history_unavailable | 1665 | 16.366 | 23.024 | 33.9 | 18.212 | 18.967 | 3.98 | 3.81 | 0.070 |
| opposition_history_sparse_1_4 | 3334 | 17.982 | 24.778 | 72.0 | 18.400 | 18.877 | 2.53 | 3.15 | 0.058 |
| opposition_history_established_5_plus | 2165 | 23.150 | 30.939 | 99.7 | 23.143 | 23.595 | 1.92 | 2.58 | 0.049 |
| venue_history_unavailable | 3107 | 17.395 | 24.316 | 59.8 | 18.752 | 19.425 | 3.47 | 3.44 | 0.064 |
| venue_history_sparse_1_4 | 3097 | 20.217 | 27.945 | 75.5 | 21.184 | 21.737 | 2.55 | 2.59 | 0.048 |
| venue_history_established_5_plus | 960 | 21.524 | 27.882 | 96.7 | 21.599 | 21.602 | 0.01 | 2.89 | 0.055 |

### Reliability and errors

- Mean signed error (prediction − actual): -0.080 runs; median signed error: 6.603 runs. Positive means average overprediction.
- Overprediction rate: 63.6%; underprediction rate: 36.4%.
- 95th percentile absolute error: 53.295 runs. Large errors and top-1%-actual observations are retained in `data/processed/model_experiments/explainability/odi/large_errors_and_extreme_scores.csv`.
- Top-1%-actual subgroup: 75 rows; MAE 108.283, RMSE 110.541.
- All difficult and extreme-score observations remain in the reported metrics; the error extract is diagnostic only.

## T20I — xgboost

Saved test partition: 2026-01-07 to 2026-12-02; n=8959. The selected model's prediction coverage is 100% because the fitted preprocessing pipeline imputes missing feature values.

### Calendar-year stability

| Year | Rows | Model MAE | Model RMSE | Rolling-10 MAE | Rolling-10 RMSE | Paired MAE improvement % |
| --- | --- | --- | --- | --- | --- | --- |
| 2026 | 8959 | 12.750 | 17.866 | 14.116 | 19.717 | 0.77 |

### History, score, and context subgroups

Score bands use the training-target P33/P67 cutoffs (not test-fitted cutoffs). Paired metrics compare model and rolling-ten on exactly the rows where rolling-ten exists; full-cohort model metrics preserve all test observations.

| Group | Rows | Model MAE | Model RMSE | Rolling-10 coverage % | Paired model MAE | Paired baseline MAE | MAE improvement % | RMSE improvement % | Paired R² difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| player_history_limited_lt_10 | 3171 | 10.455 | 15.280 | 0.0 | — | — | — | — | — |
| player_history_moderate_10_49 | 4367 | 13.086 | 17.845 | 100.0 | 13.086 | 13.072 | -0.10 | 2.61 | 0.048 |
| player_history_extensive_ge_50 | 1421 | 16.841 | 22.647 | 100.0 | 16.841 | 17.326 | 2.80 | 3.59 | 0.070 |
| prediction_history_0 | 472 | 9.827 | 14.149 | 0.0 | — | — | — | — | — |
| prediction_history_1-4 | 1384 | 10.506 | 15.782 | 0.0 | — | — | — | — | — |
| prediction_history_5-9 | 1315 | 10.628 | 15.132 | 0.0 | — | — | — | — | — |
| prediction_history_10-24 | 2556 | 11.952 | 16.261 | 100.0 | 11.952 | 11.901 | -0.42 | 2.44 | 0.045 |
| prediction_history_25+ | 3232 | 15.633 | 21.134 | 100.0 | 15.633 | 15.868 | 1.48 | 3.18 | 0.060 |
| actual_score_low | 3275 | 12.025 | 13.423 | 54.9 | 14.237 | 12.802 | -11.21 | 1.41 | 3.468 |
| actual_score_medium | 2912 | 7.179 | 8.973 | 65.4 | 8.619 | 9.176 | 6.07 | 14.18 | 2.721 |
| actual_score_high | 2772 | 19.460 | 27.096 | 75.2 | 18.736 | 19.766 | 5.21 | 1.51 | 0.051 |
| opposition_history_unavailable | 4074 | 11.506 | 16.508 | 44.9 | 13.369 | 13.348 | -0.16 | 2.17 | 0.039 |
| opposition_history_sparse_1_4 | 3660 | 12.826 | 17.612 | 75.1 | 13.244 | 13.344 | 0.75 | 3.44 | 0.063 |
| opposition_history_established_5_plus | 1225 | 16.662 | 22.394 | 98.7 | 16.711 | 17.033 | 1.89 | 3.02 | 0.058 |
| venue_history_unavailable | 3309 | 11.632 | 16.256 | 50.8 | 13.430 | 13.596 | 1.22 | 3.89 | 0.073 |
| venue_history_sparse_1_4 | 4137 | 12.878 | 18.123 | 64.5 | 13.881 | 14.061 | 1.28 | 3.15 | 0.058 |
| venue_history_established_5_plus | 1513 | 14.849 | 20.351 | 95.0 | 14.919 | 14.827 | -0.62 | 1.73 | 0.031 |

### Reliability and errors

- Mean signed error (prediction − actual): 0.530 runs; median signed error: 5.303 runs. Positive means average overprediction.
- Overprediction rate: 65.9%; underprediction rate: 34.1%.
- 95th percentile absolute error: 35.590 runs. Large errors and top-1%-actual observations are retained in `data/processed/model_experiments/explainability/t20i/large_errors_and_extreme_scores.csv`.
- Top-1%-actual subgroup: 91 rows; MAE 81.454, RMSE 82.897.
- All difficult and extreme-score observations remain in the reported metrics; the error extract is diagnostic only.
