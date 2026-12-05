#!/usr/bin/env python
"""Independent SHAP Audit for Checkpoint 2.5

Tests SHAP mathematical correctness for Test, ODI, and T20I formats.
"""

import numpy as np
import pandas as pd
import shap
import joblib
from pathlib import Path
from scipy import sparse
from sklearn.compose import ColumnTransformer

# Load model artifacts
artifacts = {}
for fmt in ['test', 'odi', 't20i']:
    if fmt == 'test':
        model_path = Path('data/processed/model_experiments/ml_models/test/artifacts/xgboost.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')
    elif fmt == 'odi':
        model_path = Path('data/processed/model_experiments/ml_models/odi/artifacts/random_forest.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/odi/artifacts/preprocessor.joblib')
    else:
        model_path = Path('data/processed/model_experiments/ml_models/t20i/artifacts/xgboost.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/t20i/artifacts/preprocessor.joblib')
    
    model = joblib.load(model_path)
    preprocessor = joblib.load(preproc_path)
    artifacts[fmt] = {'model': model, 'preprocessor': preprocessor}

# Sample raw features (24 columns in PREDICTOR_COLUMNS order)
# These are realistic values for a batsman
PREDICTOR_COLUMNS = [
    "innings_number",
    "opposition_team_id",
    "venue_id",
    "venue_name",
    "prior_format_innings",
    "prior_format_runs",
    "prior_format_outs",
    "prior_format_balls_faced",
    "prior_runs_last_innings",
    "runs_mean_last_5",
    "runs_mean_last_10",
    "runs_stddev_last_5",
    "runs_variance_last_5",
    "runs_stddev_last_10",
    "runs_variance_last_10",
    "strike_rate_last_5",
    "strike_rate_last_10",
    "career_average_before",
    "career_strike_rate_before",
    "opposition_innings_before",
    "opposition_runs_mean_before",
    "venue_innings_before",
    "venue_runs_mean_before",
    "days_since_previous_same_format_innings",
]

# Sample feature values (some nulls to test imputation) - as DataFrame
sample_df = pd.DataFrame([{
    "innings_number": 1,
    "opposition_team_id": "Team B",
    "venue_id": "v-1",
    "venue_name": "Ground One",
    "prior_format_innings": 50,
    "prior_format_runs": 2500,
    "prior_format_outs": 45,
    "prior_format_balls_faced": 3000,
    "prior_runs_last_innings": 42,
    "runs_mean_last_5": 45.0,
    "runs_mean_last_10": 50.0,
    "runs_stddev_last_5": 15.0,
    "runs_variance_last_5": 225.0,
    "runs_stddev_last_10": 18.0,
    "runs_variance_last_10": 324.0,
    "strike_rate_last_5": 85.0,
    "strike_rate_last_10": 80.0,
    "career_average_before": 55.5,
    "career_strike_rate_before": 83.3,
    "opposition_innings_before": 10,
    "opposition_runs_mean_before": 48.0,
    "venue_innings_before": 15,
    "venue_runs_mean_before": 40.0,
    "days_since_previous_same_format_innings": 30,
}], columns=PREDICTOR_COLUMNS)

sample_features = sample_df.to_numpy(dtype=object)

SHAP_ATOL = 1e-4
SHAP_RTOL = 1e-5

print("=" * 80)
print("INDEPENDENT SHAP AUDIT - CHECKPOINT 2.5")
print("=" * 80)

for fmt in ['test', 'odi', 't20i']:
    print(f"\n{'='*80}")
    print(f"FORMAT: {fmt.upper()}")
    print(f"{'='*80}")
    
    model = artifacts[fmt]['model']
    preprocessor = artifacts[fmt]['preprocessor']
    
    is_xgboost = model.__class__.__module__.startswith("xgboost")
    print(f"Model type: {type(model).__module__}.{type(model).__name__}")
    print(f"Is XGBoost: {is_xgboost}")
    
    # Transform features
    transformed = preprocessor.transform(sample_df)
    print(f"Transformed shape: {transformed.shape}")
    print(f"Transformed type: {type(transformed)}")
    print(f"Is sparse: {sparse.issparse(transformed)}")
    
    feature_names = list(preprocessor.get_feature_names_out())
    print(f"Feature names count: {len(feature_names)}")
    print(f"First 10 feature names: {feature_names[:10]}")
    
    # Prepare evaluation values
    if is_xgboost:
        evaluation_values = transformed
    else:
        evaluation_values = transformed.toarray() if sparse.issparse(transformed) else transformed
    
    # Model prediction
    prediction_array = model.predict(evaluation_values)
    if not isinstance(prediction_array, np.ndarray):
        prediction_array = np.asarray(prediction_array)
    prediction = float(prediction_array[0])
    print(f"\nModel prediction: {prediction}")
    
    # Create SHAP explainer
    explainer = shap.TreeExplainer(
        model,
        data=None,  # No background data needed for tree_path_dependent
        feature_perturbation="tree_path_dependent",
        model_output="raw",
        feature_names=feature_names,
    )
    
    # Get SHAP explanation
    explanation = explainer(evaluation_values, check_additivity=False)
    
    shap_values = np.asarray(explanation.values, dtype=float)
    expected_values = np.asarray(explanation.base_values, dtype=float)
    
    print(f"\nSHAP values shape: {shap_values.shape}")
    print(f"Expected values shape: {expected_values.shape}")
    print(f"Expected value (base): {expected_values[0]}")
    print(f"Sum of SHAP values: {shap_values[0].sum()}")
    
    expected_value = float(expected_values[0])
    contributions = shap_values[0]
    
    # Reconstruct prediction
    reconstructed = expected_value + float(contributions.sum())
    additivity_residual = abs(reconstructed - prediction)
    
    print(f"\nReconstructed prediction: {reconstructed}")
    print(f"Additivity residual: {additivity_residual}")
    print(f"ATOL: {SHAP_ATOL}, RTOL: {SHAP_RTOL}")
    
    # Check additivity
    is_close = np.allclose(reconstructed, prediction, atol=SHAP_ATOL, rtol=SHAP_RTOL)
    print(f"Additivity check (np.allclose): {is_close}")
    
    if not is_close:
        print(f"*** ADDITIVITY FAILURE ***")
        print(f"  Residual: {additivity_residual}")
        print(f"  ATOL: {SHAP_ATOL}, RTOL: {SHAP_RTOL}")
    else:
        print(f"  PASS: Additivity within tolerance")
    
    # Check for non-finite values
    has_nan = np.any(np.isnan(shap_values))
    has_inf = np.any(np.isinf(shap_values))
    print(f"\nNon-finite SHAP values: NaN={has_nan}, Inf={has_inf}")
    
    if has_nan or has_inf:
        print(f"*** NON-FINITE VALUES DETECTED ***")
    
    # Extract feature values
    if is_xgboost and sparse.issparse(evaluation_values):
        feature_values = evaluation_values.toarray().ravel()
    else:
        feature_values = np.asarray(evaluation_values).ravel()
    
    print(f"Feature values shape: {feature_values.shape}")
    print(f"First 10 feature values: {feature_values[:10]}")
    
    # Top 10 contributions by absolute magnitude
    abs_contribs = np.abs(contributions)
    top_indices = np.argsort(abs_contribs)[::-1][:10]
    print(f"\nTop 10 contributions:")
    for idx in top_indices:
        print(f"  {feature_names[idx]}: value={feature_values[idx]:.4f}, shap={contributions[idx]:.6f}")
    
    # Verify SHAP output selection (should be single output for regression)
    if hasattr(explanation, 'values') and explanation.values.ndim == 3:
        print(f"\n*** WARNING: SHAP values has 3 dimensions (multiple outputs?) ***")
        print(f"  Shape: {explanation.values.shape}")

print("\n" + "=" * 80)
print("AUDIT COMPLETE")
print("=" * 80)
