# ML model comparison

Held-out metrics use each format's latest chronological 15% whole-match partition. The all-test table evaluates each baseline at its native coverage and each ML model on every test row. The paired table restricts all comparisons to observations for which career mean, rolling-five and rolling-ten are all available, matching the rolling-ten baseline's evaluated rows.

## All eligible test observations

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

## Exact common-coverage comparison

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

## ML deltas versus rolling-ten

### TEST

- random_forest: paired MAE 22.789 runs; +1.06% relative MAE reduction versus rolling-ten (below threshold).
- xgboost: paired MAE 22.465 runs; +2.47% relative MAE reduction versus rolling-ten (meets 2% threshold).

### ODI

- random_forest: paired MAE 20.377 runs; +2.38% relative MAE reduction versus rolling-ten (meets 2% threshold).
- xgboost: paired MAE 20.401 runs; +2.26% relative MAE reduction versus rolling-ten (meets 2% threshold).

### T20I

- random_forest: paired MAE 14.165 runs; -0.35% relative MAE reduction versus rolling-ten (below threshold).
- xgboost: paired MAE 14.008 runs; +0.77% relative MAE reduction versus rolling-ten (below threshold).


| Format | Model | Relative paired-MAE reduction | 2% practical threshold |
| --- | --- | --- | --- |
| TEST | random_forest | +1.06% | below threshold |
| TEST | xgboost | +2.47% | meets 2% threshold |
| ODI | random_forest | +2.38% | meets 2% threshold |
| ODI | xgboost | +2.26% | meets 2% threshold |
| T20I | random_forest | -0.35% | below threshold |
| T20I | xgboost | +0.77% | below threshold |

The 2% cutoff is an interpretive practical threshold for this report, not a preregistered decision or a significance test. By this criterion TEST XGBoost and both ODI models meet the cutoff; neither T20I model does. Even a reduction above the threshold is not evidence of statistical significance. Compare formats separately.

## Cohort results

See the [experiment report](./ml_model_experiment_report.md) for validation-only tuning details, test-year, history-depth and low/medium/high score breakdowns, diagnostics and limitations.
