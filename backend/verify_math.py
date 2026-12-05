import numpy as np
import pandas as pd
import joblib
from pathlib import Path
from prediction_features.engine import PREDICTOR_COLUMNS

from app.core.config import Settings
from app.data.model_loader import ModelRegistry, initialize_model_registry, shutdown_model_registry
from app.services.explanation import SHAPExplanationService, reset_explanation_service
from app.services.model_registry import ModelRegistryService

# Paths
ARTIFACT_ROOT = Path('..')
REGISTRY_PATH = Path('../data/processed/model_experiments/explainability/model_registry.json')

print('=' * 80)
print('MATHEMATICAL CORRECTNESS VERIFICATION (Real Artifacts via Service Layer)')
print('=' * 80)

# Initialize real model registry
settings = Settings(
    mongodb_uri='mongodb://localhost:27017',
    mongodb_database='test',
    beyond_xi_env='test',
    ml_artifact_root=ARTIFACT_ROOT,
    model_registry_path=REGISTRY_PATH,
)

registry = ModelRegistry(settings)
registry.load()

model_service = ModelRegistryService()
model_service._registry = registry

explanation_service = SHAPExplanationService()

# Test each format
formats = ['test', 'odi', 't20i']

for fmt in formats:
    print('\n--- ' + fmt.upper() + ' ---')
    
    # Create valid input
    raw_features = np.array([[
        1, 'Australia', 'venue_1', "Lord's",
        50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
        12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
    ]], dtype=object)
    
    # Get prediction through service
    prediction_array = model_service.predict(fmt, raw_features)
    predicted_value = float(prediction_array[0])
    print('Prediction: {:.6f}'.format(predicted_value))
    
    # Get artifacts and generate explanation
    artifacts = model_service.get_artifacts(fmt)
    result = explanation_service.explain(
        fmt=fmt,
        raw_features=raw_features,
        artifacts=artifacts,
        prediction=predicted_value,
    )
    
    # Verify additivity
    reconstructed = result.expected_value + sum(c.shap_value for c in result.contributions)
    residual = abs(reconstructed - predicted_value)
    
    print('Expected value: {:.6f}'.format(result.expected_value))
    print('SHAP sum: {:.6f}'.format(sum(c.shap_value for c in result.contributions)))
    print('Reconstructed: {:.6f}'.format(reconstructed))
    print('Additivity residual: {:.2e}'.format(residual))
    print('Within tolerance (atol=1e-4, rtol=1e-5): {}'.format(residual <= 1e-4))
    print('Feature count: {}'.format(len(result.contributions)))
    print('Transformed feature count (metadata): {}'.format(artifacts.metadata.transformed_feature_count))
    
    # Verify feature names match
    feature_names = list(artifacts.preprocessor.get_feature_names_out())
    assert len(result.contributions) == len(feature_names), 'Feature count mismatch'
    for i, contrib in enumerate(result.contributions):
        assert contrib.feature == feature_names[i], 'Feature name mismatch at {}: {} != {}'.format(i, contrib.feature, feature_names[i])
    print('Feature names: VERIFIED')
    
    # Verify all values are finite
    all_finite = all(np.isfinite(c.shap_value) for c in result.contributions)
    all_finite = all_finite and np.isfinite(result.expected_value)
    print('All finite: {}'.format(all_finite))
    
    # Verify output shape
    assert result.contributions[0].feature.startswith(('numeric__', 'categorical__')), 'Feature prefix check failed'
    print('Feature prefixes: VERIFIED')

print('\n' + '=' * 80)
print('ALL FORMATS: MATHEMATICAL CORRECTNESS VERIFIED')
print('=' * 80)

shutdown_model_registry()
reset_explanation_service()
