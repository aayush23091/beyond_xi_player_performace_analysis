# SHAP explainability report

## Method

The selected saved tree models are explained with SHAP TreeExplainer using tree-path-dependent feature perturbation and raw regression outputs. The expected value follows the training-path distribution recorded by each fitted tree. Features are the fitted preprocessor's transformed numeric/missingness and one-hot columns, with their original transformed names retained. For XGBoost, SHAP receives the same sparse transformed matrix used for saved-model prediction; converting that matrix to dense changes XGBoost missing-value semantics and breaks reconciliation. Additivity is checked for every explained test prediction against the saved model prediction.

Reproduce without model fitting using `python -m ml_model_experiments.explainability_robustness` after installing `requirements-modeling.txt`.

## TEST — xgboost

- Test observations: 5186; expected values use the fitted trees' training-path distributions.
- Expected value: 27.703 runs.
- Maximum absolute additivity residual: 0.00003451 runs (tolerance: atol=0.0001, rtol=1e-05).
- SHAP values are in predicted-run units. Positive contributions raise a prediction relative to the expected value; negative contributions lower it. Rankings are descriptive model attributions, not causes.
- Global ranking: `data/processed/model_experiments/explainability/test/shap_feature_importance.csv`.
- Summary and dependence plots: `data/processed/model_experiments/explainability/test/plots/`.
- Individual explanations (all transformed features for under-, over-, and median-error examples): `data/processed/model_experiments/explainability/test/individual_explanations.csv`.

| Rank | Transformed feature | Mean |SHAP| | Mean SHAP |
| --- | --- | --- | --- |
| 1 | numeric__career_average_before | 5.4577 | -0.9658 |
| 2 | numeric__innings_number | 3.0357 | -0.0520 |
| 3 | numeric__runs_mean_last_10 | 1.1596 | -0.2600 |
| 4 | numeric__prior_format_runs | 1.1378 | 0.3343 |
| 5 | categorical__opposition_team_id_Bangladesh | 0.8210 | 0.2393 |
| 6 | numeric__prior_format_balls_faced | 0.8006 | 0.1618 |
| 7 | numeric__runs_mean_last_5 | 0.6833 | 0.0242 |
| 8 | numeric__prior_format_innings | 0.6382 | -0.4836 |
| 9 | numeric__opposition_runs_mean_before | 0.6204 | 0.0167 |
| 10 | numeric__runs_stddev_last_5 | 0.5069 | 0.0769 |

## ODI — random_forest

- Test observations: 7164; expected values use the fitted trees' training-path distributions.
- Expected value: 24.060 runs.
- Maximum absolute additivity residual: 0.00000000 runs (tolerance: atol=0.0001, rtol=1e-05).
- SHAP values are in predicted-run units. Positive contributions raise a prediction relative to the expected value; negative contributions lower it. Rankings are descriptive model attributions, not causes.
- Global ranking: `data/processed/model_experiments/explainability/odi/shap_feature_importance.csv`.
- Summary and dependence plots: `data/processed/model_experiments/explainability/odi/plots/`.
- Individual explanations (all transformed features for under-, over-, and median-error examples): `data/processed/model_experiments/explainability/odi/individual_explanations.csv`.

| Rank | Transformed feature | Mean |SHAP| | Mean SHAP |
| --- | --- | --- | --- |
| 1 | numeric__career_average_before | 1.3656 | -0.0219 |
| 2 | numeric__prior_format_balls_faced | 1.1493 | -0.1552 |
| 3 | numeric__runs_mean_last_10 | 0.8798 | 0.0064 |
| 4 | numeric__prior_format_runs | 0.7704 | 0.0815 |
| 5 | numeric__runs_mean_last_5 | 0.7272 | 0.0183 |
| 6 | numeric__prior_format_outs | 0.6687 | -0.0900 |
| 7 | numeric__runs_stddev_last_10 | 0.6455 | 0.0029 |
| 8 | numeric__runs_variance_last_10 | 0.6249 | -0.0057 |
| 9 | numeric__runs_stddev_last_5 | 0.6213 | 0.0241 |
| 10 | numeric__opposition_runs_mean_before | 0.5681 | 0.0203 |

## T20I — xgboost

- Test observations: 8959; expected values use the fitted trees' training-path distributions.
- Expected value: 15.632 runs.
- Maximum absolute additivity residual: 0.00002454 runs (tolerance: atol=0.0001, rtol=1e-05).
- SHAP values are in predicted-run units. Positive contributions raise a prediction relative to the expected value; negative contributions lower it. Rankings are descriptive model attributions, not causes.
- Global ranking: `data/processed/model_experiments/explainability/t20i/shap_feature_importance.csv`.
- Summary and dependence plots: `data/processed/model_experiments/explainability/t20i/plots/`.
- Individual explanations (all transformed features for under-, over-, and median-error examples): `data/processed/model_experiments/explainability/t20i/individual_explanations.csv`.

| Rank | Transformed feature | Mean |SHAP| | Mean SHAP |
| --- | --- | --- | --- |
| 1 | numeric__prior_format_runs | 2.6052 | 0.7298 |
| 2 | numeric__career_average_before | 0.9717 | -0.1762 |
| 3 | numeric__runs_mean_last_5 | 0.8048 | -0.0780 |
| 4 | numeric__runs_mean_last_10 | 0.7785 | -0.1347 |
| 5 | numeric__prior_runs_last_innings | 0.5938 | 0.0589 |
| 6 | numeric__prior_format_innings | 0.4213 | -0.2706 |
| 7 | numeric__prior_format_balls_faced | 0.4088 | 0.2039 |
| 8 | numeric__innings_number | 0.3690 | 0.0105 |
| 9 | numeric__opposition_runs_mean_before | 0.3395 | -0.0566 |
| 10 | numeric__prior_format_outs | 0.3283 | 0.1398 |
