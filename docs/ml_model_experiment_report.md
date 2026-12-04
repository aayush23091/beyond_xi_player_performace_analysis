# Random Forest and XGBoost batting-runs experiment

**Run date:** 2026-12-04  
**Target:** observed individual batter runs in a regulation innings.  
**Inputs:** the existing format-specific prediction-feature Parquet datasets. No input dataset or baseline output was modified.

## Protocol and leakage controls

Test, ODI and T20I were modeled independently using the repository's `chronological_split` utility (70%/15%/15% by whole-match count); match rows never cross partitions and dates are strictly ordered. Baseline configurations and a small prespecified parameter grid were compared using validation MAE only. The selected candidate was trained on the training partition only; neither validation nor test rows were used to fit the imputer, encoder or final model. The latest chronological partition was evaluated once after selection.

The predictor matrix is restricted to `PREDICTOR_COLUMNS`. `target_runs`, all metadata and keys (including player ID and source revision), and other post-innings outcomes are excluded. Opposition team and venue identifiers/names are categorical and one-hot encoded; player names/IDs are not features. Numeric historical/context features use training-median imputation with missingness indicators. Categorical missing values use a dedicated sentinel, one-hot encoding is fitted on training only, and unseen categories are ignored by the fitted encoder. These choices preserve all model rows without substituting a zero batting score for missing history.

All models use seed 2026, fixed four-worker execution, and CPU tree settings. Validation candidate scores and selected configurations are saved with the outputs. The linear-interpolated training-target P33/P67 define low, medium and high actual-score cohorts. History depth is split at ten prior format innings; year cohorts use test-set calendar years.

## Split sizes

| Format | Partition | Matches | Rows | First date | Last date |
| --- | --- | --- | --- | --- | --- |
| ODI | test | 395 | 7164 | 2023-08-31 | 2026-12-01 |
| ODI | train | 1838 | 32079 | 2002-06-27 | 2019-08-14 |
| ODI | validation | 394 | 7147 | 2019-08-15 | 2023-08-30 |
| T20I | test | 549 | 8959 | 2026-01-07 | 2026-12-02 |
| T20I | train | 2562 | 41593 | 2005-02-17 | 2024-12-15 |
| T20I | validation | 549 | 8879 | 2024-12-16 | 2025-12-29 |
| TEST | test | 136 | 5186 | 2023-06-01 | 2026-11-27 |
| TEST | train | 634 | 23148 | 2001-12-19 | 2019-10-10 |
| TEST | validation | 136 | 4931 | 2019-10-19 | 2023-04-24 |

## Validation selection

| Format | Model | Selected validation MAE | Selected configuration |
| --- | --- | --- | --- |
| ODI | random_forest | 18.789 | {"max_depth": 14, "max_features": "sqrt", "min_samples_leaf": 5, "n_estimators": 40} |
| ODI | xgboost | 18.826 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 4, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| T20I | random_forest | 12.932 | {"max_depth": 16, "max_features": "sqrt", "min_samples_leaf": 3, "n_estimators": 60} |
| T20I | xgboost | 12.841 | {"colsample_bytree": 0.85, "learning_rate": 0.04, "max_depth": 5, "min_child_weight": 8, "n_estimators": 160, "reg_lambda": 8.0, "subsample": 0.85} |
| TEST | random_forest | 22.321 | {"max_depth": 14, "max_features": "sqrt", "min_samples_leaf": 5, "n_estimators": 40} |
| TEST | xgboost | 22.162 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 4, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |

All attempted candidates:

| Format | Model | Candidate | Validation MAE | Validation RMSE | Validation R² | Configuration |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | random_forest | 0 | 22.320536665345397 | 32.64326685554089 | 0.1105026058284111 | {"max_depth": 14, "max_features": "sqrt", "min_samples_leaf": 5, "n_estimators": 40} |
| TEST | random_forest | 1 | 22.372153854043567 | 32.65438510796108 | 0.1098965794278619 | {"max_depth": 10, "max_features": "sqrt", "min_samples_leaf": 10, "n_estimators": 40} |
| TEST | random_forest | 2 | 22.46269791503675 | 32.69942837358535 | 0.1074392790187183 | {"max_depth": 16, "max_features": "sqrt", "min_samples_leaf": 3, "n_estimators": 60} |
| TEST | xgboost | 0 | 22.16237774061591 | 32.451192038755316 | 0.12093951486238497 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 4, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| TEST | xgboost | 1 | 22.179810339286153 | 32.468212277974565 | 0.12001716086257896 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 3, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| TEST | xgboost | 2 | 22.212717890231755 | 32.447771839207014 | 0.1211248025912306 | {"colsample_bytree": 0.85, "learning_rate": 0.04, "max_depth": 5, "min_child_weight": 8, "n_estimators": 160, "reg_lambda": 8.0, "subsample": 0.85} |
| ODI | random_forest | 0 | 18.78906140560296 | 26.06695643588076 | 0.11123302445876493 | {"max_depth": 14, "max_features": "sqrt", "min_samples_leaf": 5, "n_estimators": 40} |
| ODI | random_forest | 1 | 18.794339301341957 | 26.058141893564347 | 0.11183399600589361 | {"max_depth": 10, "max_features": "sqrt", "min_samples_leaf": 10, "n_estimators": 40} |
| ODI | random_forest | 2 | 18.808015744567722 | 26.06855704751299 | 0.11112387366944587 | {"max_depth": 16, "max_features": "sqrt", "min_samples_leaf": 3, "n_estimators": 60} |
| ODI | xgboost | 0 | 18.82592387744492 | 26.037807286354845 | 0.11321962511915507 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 4, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| ODI | xgboost | 1 | 18.834097330096853 | 26.05700741334744 | 0.11191132959561356 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 3, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| ODI | xgboost | 2 | 18.828952194611244 | 26.035965268947482 | 0.11334508937889043 | {"colsample_bytree": 0.85, "learning_rate": 0.04, "max_depth": 5, "min_child_weight": 8, "n_estimators": 160, "reg_lambda": 8.0, "subsample": 0.85} |
| T20I | random_forest | 0 | 12.957298024164647 | 17.70767423159112 | 0.11331518608494151 | {"max_depth": 14, "max_features": "sqrt", "min_samples_leaf": 5, "n_estimators": 40} |
| T20I | random_forest | 1 | 13.017546768147826 | 17.720576287060027 | 0.11202261381437006 | {"max_depth": 10, "max_features": "sqrt", "min_samples_leaf": 10, "n_estimators": 40} |
| T20I | random_forest | 2 | 12.93241709208998 | 17.68122270517544 | 0.11596224731779137 | {"max_depth": 16, "max_features": "sqrt", "min_samples_leaf": 3, "n_estimators": 60} |
| T20I | xgboost | 0 | 12.861653346845676 | 17.65051983149556 | 0.11902978782254592 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 4, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| T20I | xgboost | 1 | 12.876391508004891 | 17.66755159255425 | 0.11732879391022133 | {"colsample_bytree": 0.85, "learning_rate": 0.05, "max_depth": 3, "min_child_weight": 5, "n_estimators": 120, "reg_lambda": 5.0, "subsample": 0.85} |
| T20I | xgboost | 2 | 12.84117301727606 | 17.649931099804363 | 0.11908855622574466 | {"colsample_bytree": 0.85, "learning_rate": 0.04, "max_depth": 5, "min_child_weight": 8, "n_estimators": 160, "reg_lambda": 8.0, "subsample": 0.85} |

## Held-out test results (all eligible rows)

| Format | Model | Evaluated | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 4925 | 94.97% | 23.771 | 33.940 | 0.003 |
| TEST | rolling_5_mean | 4538 | 87.50% | 23.816 | 35.646 | -0.093 |
| TEST | rolling_10_mean | 4115 | 79.35% | 23.035 | 34.100 | 0.012 |
| TEST | random_forest | 5186 | 100.00% | 22.210 | 32.314 | 0.079 |
| TEST | xgboost | 5186 | 100.00% | 21.950 | 32.122 | 0.090 |
| ODI | career_mean | 6787 | 94.74% | 21.289 | 28.218 | 0.013 |
| ODI | rolling_5_mean | 5971 | 83.35% | 21.224 | 29.286 | -0.033 |
| ODI | rolling_10_mean | 5124 | 71.52% | 20.874 | 28.527 | 0.060 |
| ODI | random_forest | 7164 | 100.00% | 19.168 | 26.424 | 0.117 |
| ODI | xgboost | 7164 | 100.00% | 19.207 | 26.423 | 0.117 |
| T20I | career_mean | 8328 | 92.96% | 14.359 | 19.783 | -0.029 |
| T20I | rolling_5_mean | 7103 | 79.28% | 13.919 | 19.797 | 0.003 |
| T20I | rolling_10_mean | 5788 | 64.61% | 14.116 | 19.717 | 0.066 |
| T20I | random_forest | 8959 | 100.00% | 12.883 | 17.956 | 0.126 |
| T20I | xgboost | 8959 | 100.00% | 12.750 | 17.866 | 0.135 |

## Paired held-out comparison

This table uses exactly the test observations with all three baseline historical estimates available (including rolling-ten). Both ML models predict every such observation after train-fitted preprocessing; baseline and model metrics therefore share the same rows.

| Format | Model | Evaluated | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 4115 | 100.00% | 23.821 | 33.588 | 0.042 |
| TEST | rolling_5_mean | 4115 | 100.00% | 24.153 | 35.994 | -0.101 |
| TEST | rolling_10_mean | 4115 | 100.00% | 23.035 | 34.100 | 0.012 |
| TEST | random_forest | 4115 | 100.00% | 22.789 | 32.861 | 0.083 |
| TEST | xgboost | 4115 | 100.00% | 22.465 | 32.666 | 0.093 |
| ODI | career_mean | 5124 | 100.00% | 21.799 | 28.359 | 0.071 |
| ODI | rolling_5_mean | 5124 | 100.00% | 21.793 | 29.973 | -0.038 |
| ODI | rolling_10_mean | 5124 | 100.00% | 20.874 | 28.527 | 0.060 |
| ODI | random_forest | 5124 | 100.00% | 20.377 | 27.697 | 0.114 |
| ODI | xgboost | 5124 | 100.00% | 20.401 | 27.696 | 0.114 |
| T20I | career_mean | 5788 | 100.00% | 15.144 | 19.988 | 0.040 |
| T20I | rolling_5_mean | 5788 | 100.00% | 14.689 | 20.593 | -0.019 |
| T20I | rolling_10_mean | 5788 | 100.00% | 14.116 | 19.717 | 0.066 |
| T20I | random_forest | 5788 | 100.00% | 14.165 | 19.242 | 0.110 |
| T20I | xgboost | 5788 | 100.00% | 14.008 | 19.136 | 0.120 |

## Performance by actual-score range

### Low Scoring

| Format | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 1824 | 93.80% | 22.525 | 27.743 | -176.258 |
| TEST | rolling_5_mean | 1824 | 86.35% | 19.346 | 26.293 | -157.608 |
| TEST | rolling_10_mean | 1824 | 77.14% | 19.330 | 24.705 | -139.595 |
| TEST | random_forest | 1824 | 100.00% | 20.767 | 24.188 | -134.101 |
| TEST | xgboost | 1824 | 100.00% | 20.177 | 23.643 | -128.077 |
| ODI | career_mean | 2427 | 92.67% | 21.526 | 25.913 | -161.951 |
| ODI | rolling_5_mean | 2427 | 79.19% | 18.741 | 24.758 | -147.793 |
| ODI | rolling_10_mean | 2427 | 65.51% | 19.341 | 24.013 | -137.842 |
| ODI | random_forest | 2427 | 100.00% | 18.087 | 20.592 | -102.396 |
| ODI | xgboost | 2427 | 100.00% | 18.151 | 20.917 | -105.686 |
| T20I | career_mean | 3275 | 89.80% | 13.908 | 17.491 | -154.305 |
| T20I | rolling_5_mean | 3275 | 73.53% | 11.648 | 15.523 | -118.495 |
| T20I | rolling_10_mean | 3275 | 54.93% | 12.802 | 15.796 | -122.679 |
| T20I | random_forest | 3275 | 100.00% | 12.351 | 13.653 | -94.589 |
| T20I | xgboost | 3275 | 100.00% | 12.025 | 13.423 | -91.402 |

### Medium Scoring

| Format | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 1780 | 95.39% | 17.386 | 22.121 | -13.603 |
| TEST | rolling_5_mean | 1780 | 87.53% | 16.344 | 23.187 | -15.015 |
| TEST | rolling_10_mean | 1780 | 78.65% | 15.467 | 20.445 | -11.423 |
| TEST | random_forest | 1780 | 100.00% | 14.071 | 17.084 | -7.597 |
| TEST | xgboost | 1780 | 100.00% | 13.370 | 16.797 | -7.310 |
| ODI | career_mean | 2421 | 94.47% | 15.893 | 20.267 | -12.056 |
| ODI | rolling_5_mean | 2421 | 83.27% | 14.167 | 18.837 | -10.319 |
| ODI | rolling_10_mean | 2421 | 71.46% | 13.626 | 17.644 | -8.934 |
| ODI | random_forest | 2421 | 100.00% | 10.663 | 13.189 | -4.581 |
| ODI | xgboost | 2421 | 100.00% | 10.959 | 13.559 | -4.898 |
| T20I | career_mean | 2912 | 93.34% | 10.843 | 14.685 | -14.697 |
| T20I | rolling_5_mean | 2912 | 79.22% | 9.318 | 12.803 | -10.907 |
| T20I | rolling_10_mean | 2912 | 65.42% | 9.176 | 12.008 | -9.325 |
| T20I | random_forest | 2912 | 100.00% | 7.228 | 8.978 | -4.889 |
| T20I | xgboost | 2912 | 100.00% | 7.179 | 8.973 | -4.882 |

### High Scoring

| Format | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 1582 | 95.83% | 32.328 | 48.225 | -0.539 |
| TEST | rolling_5_mean | 1582 | 88.81% | 37.112 | 52.278 | -0.811 |
| TEST | rolling_10_mean | 1582 | 82.68% | 35.120 | 50.539 | -0.707 |
| TEST | random_forest | 1582 | 100.00% | 33.030 | 49.193 | -0.631 |
| TEST | xgboost | 1582 | 100.00% | 33.650 | 49.199 | -0.632 |
| ODI | career_mean | 2316 | 97.19% | 26.534 | 36.230 | -0.683 |
| ODI | rolling_5_mean | 2316 | 87.78% | 30.570 | 39.845 | -0.991 |
| ODI | rolling_10_mean | 2316 | 77.89% | 29.176 | 38.789 | -0.833 |
| ODI | random_forest | 2316 | 100.00% | 29.192 | 39.161 | -0.968 |
| ODI | xgboost | 2316 | 100.00% | 28.936 | 38.847 | -0.937 |
| T20I | career_mean | 2772 | 96.28% | 18.437 | 25.777 | -0.602 |
| T20I | rolling_5_mean | 2772 | 86.15% | 20.653 | 27.647 | -0.848 |
| T20I | rolling_10_mean | 2772 | 75.18% | 19.766 | 27.066 | -0.714 |
| T20I | random_forest | 2772 | 100.00% | 19.453 | 27.151 | -0.795 |
| T20I | xgboost | 2772 | 100.00% | 19.460 | 27.096 | -0.788 |



## Performance by history depth

### Extensive History Ge 10

| Format | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 4115 | 100.00% | 23.821 | 33.588 | 0.042 |
| TEST | rolling_5_mean | 4115 | 100.00% | 24.153 | 35.994 | -0.101 |
| TEST | rolling_10_mean | 4115 | 100.00% | 23.035 | 34.100 | 0.012 |
| TEST | random_forest | 4115 | 100.00% | 22.789 | 32.861 | 0.083 |
| TEST | xgboost | 4115 | 100.00% | 22.465 | 32.666 | 0.093 |
| ODI | career_mean | 5124 | 100.00% | 21.799 | 28.359 | 0.071 |
| ODI | rolling_5_mean | 5124 | 100.00% | 21.793 | 29.973 | -0.038 |
| ODI | rolling_10_mean | 5124 | 100.00% | 20.874 | 28.527 | 0.060 |
| ODI | random_forest | 5124 | 100.00% | 20.377 | 27.697 | 0.114 |
| ODI | xgboost | 5124 | 100.00% | 20.401 | 27.696 | 0.114 |
| T20I | career_mean | 5788 | 100.00% | 15.144 | 19.988 | 0.040 |
| T20I | rolling_5_mean | 5788 | 100.00% | 14.689 | 20.593 | -0.019 |
| T20I | rolling_10_mean | 5788 | 100.00% | 14.116 | 19.717 | 0.066 |
| T20I | random_forest | 5788 | 100.00% | 14.165 | 19.242 | 0.110 |
| T20I | xgboost | 5788 | 100.00% | 14.008 | 19.136 | 0.120 |

### Limited History Lt 10

| Format | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- |
| TEST | career_mean | 1071 | 75.63% | 23.517 | 35.677 | -0.228 |
| TEST | rolling_5_mean | 1071 | 39.50% | 20.542 | 32.064 | -0.031 |
| TEST | rolling_10_mean | 1071 | 0.00% | — | — | — |
| TEST | random_forest | 1071 | 100.00% | 19.983 | 30.116 | 0.047 |
| TEST | xgboost | 1071 | 100.00% | 19.974 | 29.941 | 0.058 |
| ODI | career_mean | 2040 | 81.52% | 19.716 | 27.780 | -0.292 |
| ODI | rolling_5_mean | 2040 | 41.52% | 17.783 | 24.727 | -0.051 |
| ODI | rolling_10_mean | 2040 | 0.00% | — | — | — |
| ODI | random_forest | 2040 | 100.00% | 16.133 | 22.916 | 0.072 |
| ODI | xgboost | 2040 | 100.00% | 16.207 | 22.919 | 0.071 |
| T20I | career_mean | 3171 | 80.10% | 12.571 | 19.308 | -0.344 |
| T20I | rolling_5_mean | 3171 | 41.47% | 10.528 | 15.819 | 0.055 |
| T20I | rolling_10_mean | 3171 | 0.00% | — | — | — |
| T20I | random_forest | 3171 | 100.00% | 10.542 | 15.333 | 0.093 |
| T20I | xgboost | 3171 | 100.00% | 10.455 | 15.280 | 0.099 |



## Performance by test year

| Format | Year | Model | Rows | Coverage | MAE | RMSE | R² |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TEST | 2023 | career_mean | 602 | 95.85% | 24.007 | 33.909 | -0.070 |
| TEST | 2023 | rolling_5_mean | 602 | 92.19% | 24.564 | 36.224 | -0.193 |
| TEST | 2023 | rolling_10_mean | 602 | 85.55% | 23.610 | 34.536 | -0.040 |
| TEST | 2023 | random_forest | 602 | 100.00% | 21.579 | 31.618 | 0.078 |
| TEST | 2023 | xgboost | 602 | 100.00% | 21.338 | 31.689 | 0.074 |
| TEST | 2024 | career_mean | 1964 | 95.26% | 23.537 | 32.612 | -0.016 |
| TEST | 2024 | rolling_5_mean | 1964 | 87.37% | 22.856 | 33.797 | -0.070 |
| TEST | 2024 | rolling_10_mean | 1964 | 78.05% | 22.045 | 31.941 | 0.024 |
| TEST | 2024 | random_forest | 1964 | 100.00% | 21.980 | 31.062 | 0.058 |
| TEST | 2024 | xgboost | 1964 | 100.00% | 21.716 | 30.780 | 0.075 |
| TEST | 2025 | career_mean | 1510 | 94.77% | 23.830 | 35.228 | 0.020 |
| TEST | 2025 | rolling_5_mean | 1510 | 86.23% | 24.835 | 38.192 | -0.085 |
| TEST | 2025 | rolling_10_mean | 1510 | 77.55% | 24.365 | 37.565 | 0.010 |
| TEST | 2025 | random_forest | 1510 | 100.00% | 22.261 | 33.332 | 0.103 |
| TEST | 2025 | xgboost | 1510 | 100.00% | 21.865 | 33.049 | 0.118 |
| TEST | 2026 | career_mean | 1110 | 94.23% | 23.978 | 34.489 | 0.041 |
| TEST | 2026 | rolling_5_mean | 1110 | 86.94% | 23.718 | 34.950 | -0.096 |
| TEST | 2026 | rolling_10_mean | 1110 | 80.72% | 22.659 | 32.633 | 0.018 |
| TEST | 2026 | random_forest | 1110 | 100.00% | 22.889 | 33.432 | 0.073 |
| TEST | 2026 | xgboost | 1110 | 100.00% | 22.815 | 33.376 | 0.077 |
| ODI | 2023 | career_mean | 1391 | 97.05% | 22.233 | 29.254 | 0.078 |
| ODI | 2023 | rolling_5_mean | 1391 | 90.29% | 22.279 | 30.670 | 0.005 |
| ODI | 2023 | rolling_10_mean | 1391 | 81.09% | 22.455 | 30.280 | 0.075 |
| ODI | 2023 | random_forest | 1391 | 100.00% | 20.187 | 28.047 | 0.142 |
| ODI | 2023 | xgboost | 1391 | 100.00% | 20.076 | 27.938 | 0.148 |
| ODI | 2024 | career_mean | 1552 | 92.85% | 20.773 | 27.162 | -0.122 |
| ODI | 2024 | rolling_5_mean | 1552 | 78.16% | 19.339 | 26.303 | -0.045 |
| ODI | 2024 | rolling_10_mean | 1552 | 65.34% | 19.045 | 25.478 | 0.019 |
| ODI | 2024 | random_forest | 1552 | 100.00% | 18.277 | 24.648 | 0.065 |
| ODI | 2024 | xgboost | 1552 | 100.00% | 18.401 | 24.690 | 0.062 |
| ODI | 2025 | career_mean | 2005 | 94.21% | 21.183 | 28.014 | 0.020 |
| ODI | 2025 | rolling_5_mean | 2005 | 83.44% | 21.293 | 29.261 | -0.049 |
| ODI | 2025 | rolling_10_mean | 2005 | 72.22% | 21.063 | 28.579 | 0.061 |
| ODI | 2025 | random_forest | 2005 | 100.00% | 19.106 | 26.162 | 0.124 |
| ODI | 2025 | xgboost | 2005 | 100.00% | 19.116 | 26.139 | 0.125 |
| ODI | 2026 | career_mean | 2216 | 95.08% | 21.132 | 28.432 | 0.030 |
| ODI | 2026 | rolling_5_mean | 2216 | 82.54% | 21.687 | 30.199 | -0.046 |
| ODI | 2026 | rolling_10_mean | 2216 | 69.22% | 20.742 | 29.051 | 0.062 |
| ODI | 2026 | random_forest | 2216 | 100.00% | 19.209 | 26.808 | 0.119 |
| ODI | 2026 | xgboost | 2216 | 100.00% | 19.308 | 26.872 | 0.115 |
| T20I | 2026 | career_mean | 8959 | 92.96% | 14.359 | 19.783 | -0.029 |
| T20I | 2026 | rolling_5_mean | 8959 | 79.28% | 13.919 | 19.797 | 0.003 |
| T20I | 2026 | rolling_10_mean | 8959 | 64.61% | 14.116 | 19.717 | 0.066 |
| T20I | 2026 | random_forest | 8959 | 100.00% | 12.883 | 17.956 | 0.126 |
| T20I | 2026 | xgboost | 8959 | 100.00% | 12.750 | 17.866 | 0.135 |

R² can be unstable for narrow score bands because target variance within a band is restricted; interpret MAE/RMSE as the primary within-band error summaries.

## Diagnostics and interpretation

Actual-versus-predicted and residual-distribution plots, feature-importance tables/plots, metrics, and row-level test predictions are saved under `data/processed/model_experiments/ml_models/`. Feature importance is a model-specific measure of split/usefulness in these fitted trees, not causation or SHAP explainability. No SHAP values were calculated.

The paired table is the primary comparison. A lower test MAE is a descriptive result, not evidence of statistical significance; no confidence intervals or hypothesis tests were run. A model is not described as successful unless its paired MAE improvement over rolling-ten is practically material, and each format is interpreted separately. These predictions estimate recorded observed runs rather than a full-opportunity innings score: source data cannot reliably identify per-innings interruptions. Same-date match ordering is deterministic but not a claim about within-day chronology.

Reproduce with `python -m ml_model_experiments` after installing `requirements-modeling.txt`. Outputs live in `data/processed/model_experiments/ml_models/`; this run does not overwrite the baseline experiment directory.
