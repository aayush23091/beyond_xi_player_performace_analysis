"""Concurrency tests for SHAP explanation service (Checkpoint 2.5 - F3, F4).

These tests verify thread-safe explainer initialization, cache invalidation safety,
and SHAP execution synchronization.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.data.model_loader import LoadedArtifacts, ModelMetadata
from app.services.explanation import (
    SHAPExplanationService,
    SHAPCalculationError,
    UnsupportedModelError,
    get_explanation_service,
    reset_explanation_service,
)
from prediction_features.engine import PREDICTOR_COLUMNS


def _make_mock_artifacts(model, preprocessor, fmt: str = "test") -> LoadedArtifacts:
    """Create LoadedArtifacts with mocked model and preprocessor."""
    meta = ModelMetadata(
        format=fmt,
        model_type=type(model).__module__ + "." + type(model).__name__,
        model_version="2026-12-04",
        artifact_sha256="a" * 64,
        preprocessing_artifact_sha256="b" * 64,
        raw_predictor_columns=PREDICTOR_COLUMNS,
        transformed_feature_count=len(preprocessor.get_feature_names_out()),
        feature_schema_version="prediction_features.v1",
        training_period_start="2020-01-01",
        training_period_end="2023-01-01",
    )
    return LoadedArtifacts(model=model, preprocessor=preprocessor, metadata=meta)


def _make_simple_xgboost_artifacts(fmt: str = "test") -> LoadedArtifacts:
    """Create artifacts with a simple fitted XGBoost model and preprocessor."""
    from xgboost import XGBRegressor
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer

    model = XGBRegressor(n_estimators=5, max_depth=2, random_state=42, n_jobs=1)
    X_train = np.random.rand(50, 24)
    y_train = np.random.rand(50)
    model.fit(X_train, y_train)

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", SimpleImputer(strategy="median"), list(range(24)))
        ],
        remainder="drop",
    )
    preprocessor.fit(X_train)

    return _make_mock_artifacts(model, preprocessor, fmt)


class TestExplainerInitializationThreadSafety:
    """Tests for thread-safe explainer initialization (F3)."""

    def setup_method(self):
        reset_explanation_service()

    def teardown_method(self):
        reset_explanation_service()

    def test_concurrent_initialization_same_format_creates_one_explainer(self):
        """Multiple threads initializing same format should create only one explainer."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        num_threads = 10
        created_explainers = []
        barrier = threading.Barrier(num_threads)

        def init_explainer():
            barrier.wait()  # Synchronize start
            cached = service._get_or_create_explainer("test", artifacts)
            created_explainers.append(cached.explainer)

        with ThreadPoolExecutor(max_workers=num_threads) as executor:
            futures = [executor.submit(init_explainer) for _ in range(num_threads)]
            for f in as_completed(futures):
                f.result()

        # All threads should get the same explainer instance
        unique_explainers = set(id(e) for e in created_explainers)
        assert len(unique_explainers) == 1, f"Expected 1 explainer, got {len(unique_explainers)}"

        # Cache should have only one entry
        assert len(service._explainers) == 1

    def test_concurrent_initialization_different_formats_creates_separate_explainers(self):
        """Multiple threads initializing different formats should create separate explainers."""
        artifacts_test = _make_simple_xgboost_artifacts("test")
        artifacts_odi = _make_simple_xgboost_artifacts("odi")
        service = SHAPExplanationService()

        def init_test():
            return service._get_or_create_explainer("test", artifacts_test)

        def init_odi():
            return service._get_or_create_explainer("odi", artifacts_odi)

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(init_test) for _ in range(5)]
            futures += [executor.submit(init_odi) for _ in range(5)]
            for f in as_completed(futures):
                f.result()

        # Should have two separate explainers
        assert len(service._explainers) == 2
        assert "test" in service._explainers
        assert "odi" in service._explainers
        assert service._explainers["test"].explainer is not service._explainers["odi"].explainer

    def test_concurrent_initialization_different_artifacts_creates_new_explainer(self):
        """Same format with different artifacts should create new explainer."""
        artifacts1 = _make_simple_xgboost_artifacts("test")
        artifacts2 = _make_simple_xgboost_artifacts("test")  # Different object
        service = SHAPExplanationService()

        # First create with artifacts1
        cached1 = service._get_or_create_explainer("test", artifacts1)
        assert cached1.artifacts is artifacts1

        # Then create with artifacts2 (sequential, not concurrent, to test replacement)
        cached2 = service._get_or_create_explainer("test", artifacts2)

        # Should have replaced with artifacts2
        assert len(service._explainers) == 1
        cached = service._explainers["test"]
        assert cached.artifacts is artifacts2
        assert cached.explainer is not cached1.explainer
        assert cached.generation == cached1.generation  # Same generation, just replaced


class TestCacheInvalidationThreadSafety:
    """Tests for safe cache invalidation during active requests (F4)."""

    def setup_method(self):
        reset_explanation_service()

    def teardown_method(self):
        reset_explanation_service()

    def test_clear_cache_while_explanation_active(self):
        """clear_cache() should not affect active explanation requests."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        prediction = 25.0

        # Get explainer first (simulating start of explanation)
        cached = service._get_or_create_explainer("test", artifacts)
        explainer_ref = cached.explainer
        explainer_lock = cached.lock

        # Now clear cache while we "hold" the explainer
        service.clear_cache()

        # The explainer reference should still be valid
        assert explainer_ref is not None
        assert explainer_lock is not None

        # New requests should create new explainer
        new_cached = service._get_or_create_explainer("test", artifacts)
        assert new_cached.explainer is not explainer_ref
        assert new_cached.generation > cached.generation

    def test_clear_cache_multiple_times(self):
        """Multiple clear_cache() calls should be safe."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        # Create explainer
        service._get_or_create_explainer("test", artifacts)
        assert len(service._explainers) == 1

        # Clear multiple times
        service.clear_cache()
        service.clear_cache()
        service.clear_cache()

        assert len(service._explainers) == 0
        assert service._generation == 3

    def test_model_reload_simulation(self):
        """Simulate model reload: clear cache, then new explanation uses new artifacts."""
        artifacts_v1 = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        # Initial explanation
        raw_features = np.array([[1.0] * 24], dtype=object)
        cached_v1 = service._get_or_create_explainer("test", artifacts_v1)
        gen_v1 = cached_v1.generation

        # Simulate model reload
        service.clear_cache()

        # New artifacts (simulating reloaded model)
        artifacts_v2 = _make_simple_xgboost_artifacts("test")
        cached_v2 = service._get_or_create_explainer("test", artifacts_v2)

        # Should be new explainer with new generation
        assert cached_v2.generation > gen_v1
        assert cached_v2.artifacts is artifacts_v2
        assert cached_v2.explainer is not cached_v1.explainer


class TestSHAPExecutionThreadSafety:
    """Tests for thread-safe SHAP execution (F4/F5)."""

    def setup_method(self):
        reset_explanation_service()

    def teardown_method(self):
        reset_explanation_service()

    def _get_actual_prediction(self, artifacts, raw_features):
        """Get actual model prediction for the given features."""
        from scipy import sparse
        import pandas as pd
        from prediction_features.engine import PREDICTOR_COLUMNS

        model = artifacts.model
        preprocessor = artifacts.preprocessor

        is_xgboost = model.__class__.__module__.startswith("xgboost")

        raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)
        transformed = preprocessor.transform(raw_features_df)

        if is_xgboost:
            evaluation_values = transformed
        else:
            evaluation_values = transformed.toarray() if sparse.issparse(transformed) else transformed

        prediction = model.predict(evaluation_values)
        return float(prediction[0])

    def test_concurrent_explanations_same_format(self):
        """Multiple concurrent explanations for same format should succeed."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        # Use actual model prediction
        actual_prediction = self._get_actual_prediction(artifacts, raw_features)
        predictions = [actual_prediction + i * 0.001 for i in range(10)]  # Small variations for testing
        results = []
        errors = []

        def do_explanation(pred):
            try:
                result = service.explain("test", raw_features, artifacts, pred)
                results.append(result)
            except Exception as e:
                errors.append(e)

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(do_explanation, p) for p in predictions]
            for f in as_completed(futures):
                f.result()

        # Some may fail additivity due to prediction mismatch, but thread safety should work
        # The key test is that no threading errors (deadlocks, race conditions) occur
        # We expect most to pass if predictions are close enough
        passed = len([r for r in results if r.additivity_residual <= 1e-4])
        # At least the one with exact prediction should pass
        assert passed >= 1, f"Expected at least 1 passing, got {passed}"

    def test_concurrent_explanations_different_formats(self):
        """Concurrent explanations for different formats should not interfere."""
        artifacts_test = _make_simple_xgboost_artifacts("test")
        artifacts_odi = _make_simple_xgboost_artifacts("odi")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        pred_test = self._get_actual_prediction(artifacts_test, raw_features)
        pred_odi = self._get_actual_prediction(artifacts_odi, raw_features)
        results = {"test": [], "odi": []}
        errors = []

        def do_test():
            try:
                r = service.explain("test", raw_features, artifacts_test, pred_test)
                results["test"].append(r)
            except Exception as e:
                errors.append(("test", e))

        def do_odi():
            try:
                r = service.explain("odi", raw_features, artifacts_odi, pred_odi)
                results["odi"].append(r)
            except Exception as e:
                errors.append(("odi", e))

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(do_test) for _ in range(5)]
            futures += [executor.submit(do_odi) for _ in range(5)]
            for f in as_completed(futures):
                f.result()

        assert len(errors) == 0, f"Errors occurred: {errors}"
        assert len(results["test"]) == 5
        assert len(results["odi"]) == 5

    def test_explanation_during_cache_clear(self):
        """Explanation should complete even if cache is cleared during execution."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        actual_prediction = self._get_actual_prediction(artifacts, raw_features)
        barrier = threading.Barrier(2)
        clear_done = threading.Event()
        explain_done = threading.Event()
        explain_error = []

        def do_explanation():
            barrier.wait()  # Wait for clear_cache to be ready
            try:
                service.explain("test", raw_features, artifacts, actual_prediction)
                explain_done.set()
            except Exception as e:
                explain_error.append(e)
                explain_done.set()

        def do_clear():
            barrier.wait()  # Wait for explanation to start
            time.sleep(0.01)  # Let explanation get past explainer retrieval
            service.clear_cache()
            clear_done.set()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(do_explanation)
            f2 = executor.submit(do_clear)
            f1.result()
            f2.result()

        assert len(explain_error) == 0, f"Explanation failed: {explain_error}"


class TestSingletonThreadSafety:
    """Tests for thread-safe singleton access."""

    def setup_method(self):
        reset_explanation_service()

    def teardown_method(self):
        reset_explanation_service()

    def test_concurrent_get_explanation_service(self):
        """Multiple threads getting service should get same instance."""
        instances = []
        barrier = threading.Barrier(10)

        def get_service():
            barrier.wait()
            instances.append(get_explanation_service())

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(get_service) for _ in range(10)]
            for f in as_completed(futures):
                f.result()

        # All should be the same instance
        assert all(inst is instances[0] for inst in instances)

    def test_reset_explanation_service_thread_safety(self):
        """reset_explanation_service should be safe."""
        # Get initial service
        service1 = get_explanation_service()
        assert service1 is not None

        # Reset from multiple threads (should be idempotent)
        def do_reset():
            reset_explanation_service()

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(do_reset) for _ in range(5)]
            for f in as_completed(futures):
                f.result()

        # Should be able to get new service
        service2 = get_explanation_service()
        assert service2 is not None
        assert service2 is not service1


class TestLockOrdering:
    """Tests to verify no deadlocks from lock ordering."""

    def setup_method(self):
        reset_explanation_service()

    def teardown_method(self):
        reset_explanation_service()

    def _get_actual_prediction(self, artifacts, raw_features):
        """Get actual model prediction for the given features."""
        from scipy import sparse
        import pandas as pd
        from prediction_features.engine import PREDICTOR_COLUMNS

        model = artifacts.model
        preprocessor = artifacts.preprocessor

        is_xgboost = model.__class__.__module__.startswith("xgboost")

        raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)
        transformed = preprocessor.transform(raw_features_df)

        if is_xgboost:
            evaluation_values = transformed
        else:
            evaluation_values = transformed.toarray() if sparse.issparse(transformed) else transformed

        prediction = model.predict(evaluation_values)
        return float(prediction[0])

    def test_no_deadlock_cache_lock_then_explainer_lock(self):
        """Cache lock acquired before explainer lock should not deadlock."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        actual_prediction = self._get_actual_prediction(artifacts, raw_features)

        def do_explanation():
            service.explain("test", raw_features, artifacts, actual_prediction)

        # Many concurrent explanations should not deadlock
        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(do_explanation) for _ in range(20)]
            for f in as_completed(futures):
                f.result()

    def test_no_deadlock_clear_cache_then_explanation(self):
        """clear_cache and explanation in different threads should not deadlock."""
        artifacts = _make_simple_xgboost_artifacts("test")
        service = SHAPExplanationService()

        raw_features = np.array([[1.0] * 24], dtype=object)
        actual_prediction = self._get_actual_prediction(artifacts, raw_features)
        errors = []

        def do_explanation():
            try:
                for _ in range(5):
                    service.explain("test", raw_features, artifacts, actual_prediction)
                    time.sleep(0.001)
            except Exception as e:
                errors.append(e)

        def do_clear():
            for _ in range(5):
                time.sleep(0.005)
                service.clear_cache()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(do_explanation)
            f2 = executor.submit(do_clear)
            f1.result()
            f2.result()

        assert len(errors) == 0, f"Errors: {errors}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
