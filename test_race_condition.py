#!/usr/bin/env python
"""Test cache race condition more carefully."""

import threading
import time
from unittest.mock import MagicMock, patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[0] / "backend"))

from app.services.explanation import SHAPExplanationService, reset_explanation_service
from app.data.model_loader import LoadedArtifacts, ModelMetadata

# Create mock artifacts
def make_mock_artifacts(fmt):
    model = MagicMock()
    model.__class__.__module__ = "xgboost.sklearn" if fmt != "odi" else "sklearn.ensemble"
    model.__class__.__name__ = "XGBRegressor" if fmt != "odi" else "RandomForestRegressor"
    
    preprocessor = MagicMock()
    preprocessor.get_feature_names_out.return_value = [f"feat_{i}" for i in range(10)]
    preprocessor.transform.return_value = [[1.0] * 10]
    
    meta = ModelMetadata(
        format=fmt,
        model_type=type(model).__module__ + "." + type(model).__name__,
        model_version="2026-12-04",
        artifact_sha256="a" * 64,
        preprocessing_artifact_sha256="b" * 64,
        raw_predictor_columns=tuple([f"feat_{i}" for i in range(24)]),
        transformed_feature_count=10,
        feature_schema_version="prediction_features.v1",
        training_period_start="2020-01-01",
        training_period_end="2023-01-01",
    )
    return LoadedArtifacts(model=model, preprocessor=preprocessor, metadata=meta)

# Use side_effect to create NEW mock each time
explainer_counter = [0]
def create_new_explainer(*args, **kwargs):
    explainer_counter[0] += 1
    m = MagicMock()
    m.id = explainer_counter[0]
    return m

with patch('app.services.explanation.shap.TreeExplainer', side_effect=create_new_explainer):
    reset_explanation_service()
    service = SHAPExplanationService()
    
    print("=" * 80)
    print("RACE CONDITION TEST")
    print("=" * 80)
    
    artifacts = make_mock_artifacts("test")
    results = []
    
    def init_explainer(fmt, artifacts):
        try:
            explainer = service._get_or_create_explainer(fmt, artifacts)
            results.append(explainer.id)
        except Exception as e:
            results.append(f"error: {e}")
    
    # Run multiple times to catch race
    for trial in range(100):
        reset_explanation_service()
        service = SHAPExplanationService()
        explainer_counter[0] = 0
        results = []
        
        threads = []
        for i in range(10):
            t = threading.Thread(target=init_explainer, args=("test", artifacts))
            threads.append(t)
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        unique_explainers = len(set(r for r in results if isinstance(r, int)))
        if unique_explainers > 1:
            print(f"TRIAL {trial}: RACE CONDITION DETECTED! {unique_explainers} explainers created")
            print(f"  Explainer IDs: {sorted(r for r in results if isinstance(r, int))}")
            break
    else:
        print("No race condition detected in 100 trials (may be timing-dependent)")

print("\n" + "=" * 80)
print("RACE TEST COMPLETE")
print("=" * 80)
