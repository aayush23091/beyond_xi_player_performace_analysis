# Final model selection report

## Selected saved models

| Format | Model | Test rows | Model coverage % | Rolling-10 coverage % | MAE | RMSE | R² | Rolling-10 MAE improvement % | Rolling-10 RMSE improvement % | Paired R² difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TEST | xgboost | 5186 | 100.0 | 79.3 | 21.950 | 32.122 | 0.090 | 2.47 | 4.20 | 0.081 |
| ODI | random_forest | 7164 | 100.0 | 71.5 | 19.168 | 26.424 | 0.117 | 2.38 | 2.91 | 0.054 |
| T20I | xgboost | 8959 | 100.0 | 64.6 | 12.750 | 17.866 | 0.135 | 0.77 | 2.95 | 0.054 |

The model MAE, RMSE and R² use all eligible test rows. Rolling-ten coverage is shown separately; percentage improvements and paired R² differences use only the shared rolling-ten-available observations. The Test XGBoost MAE gain is inconsistent by year (−0.86% in 2024, versus +3.10% in 2026); ODI Random Forest improves paired MAE in every test year (+1.28% to +4.85%). Rolling-ten has no coverage for players with fewer than 10 prior innings. Across the selected models, overprediction occurs on 63.6%–67.1% of rows; top-1%-actual-score MAE ranges from 81.5 to 159.3 runs, exposing substantial high-score tail error.

Selection follows the requested provisional choices (Test XGBoost, ODI Random Forest, T20I XGBoost); no model was retrained and no test data were used for tuning. Improvements and subgroup differences are descriptive, not significance claims. T20I's small rolling-ten advantage should be interpreted against its year and subgroup variability in the robustness report. The registry manifest is `data/processed/model_experiments/explainability/model_registry.json`.

T20I's overall paired MAE gain is small (+0.77%) and is not consistent across subgroups: paired MAE is worse for the low-score band, moderate-history players, the 10–24-history cohort, unavailable opposition history, and established venue history; gains occur in other cohorts. Its held-out test contains only 2026, so there is no cross-year consistency evidence. Treat that selection as provisional and retain rolling-ten as the primary benchmark.

## Limitations

- Models predict recorded observed batter runs; source data cannot verify full-innings opportunity or censoring.
- Models do not use player IDs and have no explicit player-specific embedding/profile.
- SHAP attributions describe fitted-model associations and are not causal effects.
- Performance is evaluated on one saved chronological test partition; subgroup results are descriptive and not paired significance tests.
- Same-date source match ordering has no precise within-day timestamp.
