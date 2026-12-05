#!/usr/bin/env python
"""Test cache and concurrency behavior of SHAPExplanationService - logic only."""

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

# Mock shap.TreeExplainer to avoid actual model requirement
with patch('app.services.explanation.shap.TreeExplainer') as mock_explainer_class:
    mock_explainer = MagicMock()
    mock_explainer_class.return_value = mock_explainer
    
    reset_explanation_service()
    service = SHAPExplanationService()
    
    print("=" * 80)
    print("CACHE AND CONCURRENCY TEST (with mocked TreeExplainer)")
    print("=" * 80)
    
    # Test 1: Basic cache behavior
    print("\n1. Basic cache behavior:")
    artifacts1 = make_mock_artifacts("test")
    explainer1 = service._get_or_create_explainer("test", artifacts1)
    print(f"   Created explainer: {explainer1 is not None}")
    print(f"   TreeExplainer called: {mock_explainer_class.call_count == 1}")
    print(f"   Cache size: {len(service._explainers)}")
    
    # Same artifacts should return cached
    explainer1_cached = service._get_or_create_explainer("test", artifacts1)
    print(f"   Same artifacts returns cached: {explainer1 is explainer1_cached}")
    print(f"   TreeExplainer still called once: {mock_explainer_class.call_count == 1}")
    
    # Different artifacts should create new
    artifacts2 = make_mock_artifacts("test")
    explainer2 = service._get_or_create_explainer("test", artifacts2)
    print(f"   Different artifacts creates new: {explainer1 is not explainer2}")
    print(f"   TreeExplainer called twice: {mock_explainer_class.call_count == 2}")
    print(f"   Cache size after: {len(service._explainers)}")
    
    # Test 2: clear_cache
    print("\n2. clear_cache:")
    service.clear_cache()
    print(f"   Cache size after clear: {len(service._explainers)}")
    print(f"   Artifacts cache cleared: {len(service._explainer_artifacts) == 0}")
    
    # Test 3: Concurrent initialization race condition
    print("\n3. Concurrent initialization test:")
    reset_explanation_service()
    service = SHAPExplanationService()
    mock_explainer_class.reset_mock()
    
    results = []
    
    def init_explainer(fmt, artifacts, delay=0):
        try:
            if delay:
                time.sleep(delay)
            explainer = service._get_or_create_explainer(fmt, artifacts)
            results.append(("success", explainer))
        except Exception as e:
            results.append(("error", str(e)))
    
    artifacts = make_mock_artifacts("test")
    
    # Start multiple threads trying to initialize the same explainer
    threads = []
    for i in range(10):
        t = threading.Thread(target=init_explainer, args=("test", artifacts, 0.001 * i))
        threads.append(t)
    
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    
    successes = [r for r in results if r[0] == "success"]
    print(f"   Threads completed: {len(results)}")
    print(f"   Successful: {len(successes)}")
    print(f"   Unique explainers created: {len(set(r[1] for r in successes))}")
    print(f"   TreeExplainer call count: {mock_explainer_class.call_count}")
    print(f"   Cache size: {len(service._explainers)}")
    print(f"   Race condition (multiple TreeExplainer calls): {mock_explainer_class.call_count > 1}")
    
    # Test 4: Cache invalidation during active request
    print("\n4. Cache invalidation during active request:")
    reset_explanation_service()
    service = SHAPExplanationService()
    mock_explainer_class.reset_mock()
    
    artifacts = make_mock_artifacts("test")
    explainer = service._get_or_create_explainer("test", artifacts)
    print(f"   Explainer created: {explainer is not None}")
    
    # Simulate active request - clear cache while "in use"
    service.clear_cache()
    print(f"   Cache cleared during active request: {len(service._explainers)}")
    
    # The old explainer is still referenced by the active request
    # New request will create new explainer
    explainer2 = service._get_or_create_explainer("test", artifacts)
    print(f"   New request creates new explainer: {explainer2 is not explainer}")
    print(f"   TreeExplainer called again: {mock_explainer_class.call_count == 1}")
    
    # Test 5: Model reload consistency
    print("\n5. Model reload consistency:")
    reset_explanation_service()
    service = SHAPExplanationService()
    mock_explainer_class.reset_mock()
    
    artifacts_v1 = make_mock_artifacts("test")
    explainer_v1 = service._get_or_create_explainer("test", artifacts_v1)
    print(f"   v1 explainer created")
    
    # Simulate model reload with new artifacts
    artifacts_v2 = make_mock_artifacts("test")
    explainer_v2 = service._get_or_create_explainer("test", artifacts_v2)
    print(f"   v2 explainer created (different artifacts): {explainer_v2 is not explainer_v1}")
    print(f"   TreeExplainer called twice: {mock_explainer_class.call_count == 2}")
    
    # Cache identity includes artifacts object identity
    print(f"   Cache keys: {list(service._explainer_artifacts.keys())}")
    print(f"   Artifacts are different objects: {artifacts_v1 is not artifacts_v2}")
    
    # Test 6: Multiple formats
    print("\n6. Multiple format isolation:")
    reset_explanation_service()
    service = SHAPExplanationService()
    mock_explainer_class.reset_mock()
    
    for fmt in ["test", "odi", "t20i"]:
        artifacts = make_mock_artifacts(fmt)
        explainer = service._get_or_create_explainer(fmt, artifacts)
        print(f"   {fmt}: explainer created, cache size={len(service._explainers)}")
    
    print(f"   Final cache keys: {list(service._explainers.keys())}")
    print(f"   TreeExplainer call count: {mock_explainer_class.call_count}")
    
    # Test 7: get_explanation_service singleton
    print("\n7. Singleton behavior:")
    from app.services.explanation import get_explanation_service, reset_explanation_service
    
    reset_explanation_service()
    s1 = get_explanation_service()
    s2 = get_explanation_service()
    print(f"   Same instance returned: {s1 is s2}")
    
    reset_explanation_service()
    s3 = get_explanation_service()
    print(f"   After reset, new instance: {s1 is not s3}")

print("\n" + "=" * 80)
print("CACHE TEST COMPLETE")
print("=" * 80)
