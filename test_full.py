import numpy as np
import pandas as pd
import joblib
from prediction_features.engine import PREDICTOR_COLUMNS

# Load test artifacts
preproc = joblib.load('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')
model = joblib.load('data/processed/model_experiments/ml_models/test/artifacts/xgboost.joblib')

print('Model type:', type(model))
print('Preprocessor type:', type(preproc))

# Create a sample feature array (24 features)
raw_features = np.array([[1, 'Australia', 'venue_1', "Lord's", 50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0, 12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30]], dtype=object)
print('Raw features shape:', raw_features.shape)

# Convert to DataFrame
raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)

# Transform
transformed = preproc.transform(raw_features_df)
print('Transformed shape:', transformed.shape)
print('Transformed type:', type(transformed))

# Predict
prediction = model.predict(transformed)
print('Prediction:', prediction)

# Test SHAP
import shap
explainer = shap.TreeExplainer(
    model,
    data=None,
    feature_perturbation="tree_path_dependent",
    model_output="raw",
    feature_names=list(preproc.get_feature_names_out()),
)
explanation = explainer(transformed, check_additivity=False)
print('SHAP values shape:', explanation.values.shape)
print('Base values shape:', explanation.base_values.shape)

shap_values = np.asarray(explanation.values, dtype=float)
expected_values = np.asarray(explanation.base_values, dtype=float)

expected_value = float(expected_values[0])
contributions = shap_values[0]

reconstructed = expected_value + float(contributions.sum())
additivity_residual = abs(reconstructed - prediction[0])

print(f'Prediction: {prediction[0]}')
print(f'Expected value: {expected_value}')
print(f'SHAP sum: {contributions.sum()}')
print(f'Reconstructed: {reconstructed}')
print(f'Additivity residual: {additivity_residual}')
print(f'PASS: {np.allclose(reconstructed, prediction[0], atol=1e-4, rtol=1e-5)}')
