import numpy as np
import pandas as pd
import joblib
from prediction_features.engine import PREDICTOR_COLUMNS
import shap

# Test all three formats
formats = ['test', 'odi', 't20i']

for fmt in formats:
    print(f'\n=== {fmt.upper()} ===')
    preproc = joblib.load(f'data/processed/model_experiments/ml_models/{fmt}/artifacts/preprocessor.joblib')
    
    if fmt == 'odi':
        model = joblib.load(f'data/processed/model_experiments/ml_models/{fmt}/artifacts/random_forest.joblib')
    else:
        model = joblib.load(f'data/processed/model_experiments/ml_models/{fmt}/artifacts/xgboost.joblib')
    
    print(f'Model type: {type(model)}')
    print(f'Preprocessor type: {type(preproc)}')
    
    # Create a sample feature array (24 features)
    raw_features = np.array([[1, 'Australia', 'venue_1', "Lord's", 50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0, 12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30]], dtype=object)
    
    # Convert to DataFrame
    raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)
    
    # Transform
    transformed = preproc.transform(raw_features_df)
    print(f'Transformed shape: {transformed.shape}')
    print(f'Transformed type: {type(transformed)}')
    
    # Predict
    prediction = model.predict(transformed)
    print(f'Prediction: {prediction[0]}')
    
    # Test SHAP
    is_xgboost = model.__class__.__module__.startswith("xgboost")
    if is_xgboost:
        evaluation_values = transformed
    else:
        from scipy import sparse
        evaluation_values = transformed.toarray() if sparse.issparse(transformed) else transformed
    
    explainer = shap.TreeExplainer(
        model,
        data=None,
        feature_perturbation="tree_path_dependent",
        model_output="raw",
        feature_names=list(preproc.get_feature_names_out()),
    )
    explanation = explainer(evaluation_values, check_additivity=False)
    print(f'SHAP values shape: {explanation.values.shape}')
    print(f'Base values shape: {explanation.base_values.shape}')
    
    shap_values = np.asarray(explanation.values, dtype=float)
    expected_values = np.asarray(explanation.base_values, dtype=float)
    
    expected_value = float(expected_values[0])
    contributions = shap_values[0]
    
    reconstructed = expected_value + float(contributions.sum())
    additivity_residual = abs(reconstructed - prediction[0])
    
    print(f'Expected value: {expected_value}')
    print(f'SHAP sum: {contributions.sum()}')
    print(f'Reconstructed: {reconstructed}')
    print(f'Additivity residual: {additivity_residual}')
    print(f'PASS: {np.allclose(reconstructed, prediction[0], atol=1e-4, rtol=1e-5)}')
