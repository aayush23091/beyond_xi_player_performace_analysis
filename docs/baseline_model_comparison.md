# Baseline model comparison

Held-out results below use the latest 15% of each format's matches after the repository's chronological whole-match split. The first table scores each baseline wherever its feature is available; rankings and error deltas use common-coverage rows where all three estimates exist.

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

### Paired common-coverage comparison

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

## Baseline ranking and error differences

### TEST

Best by paired MAE: **rolling_10_mean** (MAE 23.035; RMSE 34.100).
- rolling_5_mean paired MAE minus career-mean paired MAE: 0.332 runs (higher error).
- rolling_10_mean paired MAE minus career-mean paired MAE: -0.786 runs (improvement).

### ODI

Best by paired MAE: **rolling_10_mean** (MAE 20.874; RMSE 28.527).
- rolling_5_mean paired MAE minus career-mean paired MAE: -0.006 runs (improvement).
- rolling_10_mean paired MAE minus career-mean paired MAE: -0.925 runs (improvement).

### T20I

Best by paired MAE: **rolling_10_mean** (MAE 14.116; RMSE 19.717).
- rolling_5_mean paired MAE minus career-mean paired MAE: -0.455 runs (improvement).
- rolling_10_mean paired MAE minus career-mean paired MAE: -1.027 runs (improvement).

## Interpretation

Metric differences are descriptive only; no confidence intervals or significance tests were performed. Coverage differences are important: rolling windows are undefined until a player has enough prior innings, while the career mean is undefined until there is a prior dismissal denominator. All rows, including missing estimates, are saved and counted for coverage.

Absolute errors differ across formats: Test and ODI errors are higher than T20I errors in this snapshot, while their target run distributions are also higher. Treat those cross-format differences as descriptive rather than evidence that one format is inherently more predictable.

The companion [experiment report](./baseline_experiment_report.md) contains scoring-band, history-depth, and calendar-year breakdowns, split boundaries, and methods. The MAE chart is [baseline_mae_comparison.svg](../data/processed/model_experiments/baselines/baseline_mae_comparison.svg).
