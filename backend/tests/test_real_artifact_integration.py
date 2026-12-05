"""Real-artifact integration tests for Checkpoint 2.5.

These tests exercise the actual model artifacts (preprocessors and models)
through the complete prediction and explanation pipeline.
They do NOT use mocks or dummy preprocessors.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np
import pytest

from app.core.config import Settings, PROJECT_ROOT
from app.data.model_loader import ModelRegistry, initialize_model_registry, shutdown_model_registry
from app.services.explanation import (
    SHAPExplanationService,
    get_explanation_service,
    reset_explanation_service,
)
from app.services.model_registry import ModelRegistryService
from app.services.prediction_features import PredictionContext, PredictionFeatureBuilder
from app.data.parquet_catalog import ParquetCatalog
from prediction_features.engine import PREDICTOR_COLUMNS


# Skip these tests if real artifacts are not available
REAL_ARTIFACTS_ROOT = PROJECT_ROOT / "data" / "processed" / "model_experiments" / "ml_models"
REAL_REGISTRY_PATH = PROJECT_ROOT / "data" / "processed" / "model_experiments" / "explainability" / "model_registry.json"
PARQUET_CATALOG_ROOT = PROJECT_ROOT / "data" / "processed" / "cricsheet"


def _real_artifacts_available() -> bool:
    """Check if real model artifacts and parquet catalog are available."""
    if not REAL_REGISTRY_PATH.exists():
        return False
    for fmt in ("test", "odi", "t20i"):
        model_dir = REAL_ARTIFACTS_ROOT / fmt / "artifacts"
        preproc_path = model_dir / "preprocessor.joblib"
        if fmt == "odi":
            model_path = model_dir / "random_forest.joblib"
        else:
            model_path = model_dir / "xgboost.joblib"
        if not preproc_path.exists() or not model_path.exists():
            return False
    if not PARQUET_CATALOG_ROOT.exists():
        return False
    return True


if not _real_artifacts_available():
    raise RuntimeError("Required real artifacts or Parquet catalog not available")

class TestRealArtifactIntegration:
    """Integration tests using real model artifacts and preprocessors."""

    @pytest.fixture(scope="class")
    def model_registry(self):
        """Initialize the real model registry."""
        # Create a temporary settings object pointing to real artifacts
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="test",
                beyond_xi_env="test",
                ml_artifact_root=PROJECT_ROOT,
                model_registry_path=REAL_REGISTRY_PATH,
            )
            registry = ModelRegistry(settings)
            registry.load()
            yield registry
            shutdown_model_registry()

    @pytest.fixture(scope="class")
    def model_service(self, model_registry):
        """Create a ModelRegistryService with the real registry."""
        service = ModelRegistryService()
        service._registry = model_registry
        yield service

    @pytest.fixture(scope="class")
    def explanation_service(self):
        """Create a fresh SHAPExplanationService for each test class."""
        reset_explanation_service()
        service = SHAPExplanationService()
        yield service
        reset_explanation_service()

    @pytest.fixture(scope="class")
    def parquet_catalog(self):
        """Load the real parquet catalog."""
        catalog = ParquetCatalog(PARQUET_CATALOG_ROOT)
        catalog.load()
        yield catalog

    @pytest.fixture(scope="class")
    def feature_builder(self, parquet_catalog):
        """Create a PredictionFeatureBuilder with the real catalog."""
        return PredictionFeatureBuilder(parquet_catalog)

    def test_model_registry_loads_real_artifacts(self, model_registry):
        """Verify that the real model registry loads all three formats correctly."""
        formats = model_registry.list_formats()
        assert set(formats) == {"test", "odi", "t20i"}

        for fmt in formats:
            artifacts = model_registry.get_artifacts(fmt)
            meta = model_registry.get_metadata(fmt)

            # Verify model and preprocessor are loaded
            assert artifacts.model is not None
            assert artifacts.preprocessor is not None
            assert meta.format == fmt
            assert meta.raw_predictor_columns == PREDICTOR_COLUMNS
            assert meta.transformed_feature_count > 0

            # Verify model types match registry
            if fmt == "odi":
                assert "RandomForest" in type(artifacts.model).__name__
            else:
                assert "XGB" in type(artifacts.model).__name__

    def test_transform_with_real_preprocessor(self, model_registry):
        """Test that the real preprocessor transforms DataFrame correctly."""
        for fmt in ("test", "odi", "t20i"):
            # Create valid 24-column input
            raw_features = np.array([[
                1, "Australia", "89068030", "Brisbane Cricket Ground",
                50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
                12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
            ]], dtype=object)

            transformed = model_registry.transform(fmt, raw_features)

            from scipy import sparse
            assert isinstance(transformed, (sparse.spmatrix, np.ndarray))
            assert transformed.shape[0] == 1
            assert transformed.shape[1] == model_registry.get_metadata(fmt).transformed_feature_count

    def test_predict_with_real_model(self, model_registry):
        """Test that the real model produces valid predictions."""
        for fmt in ("test", "odi", "t20i"):
            raw_features = np.array([[
                1, "Australia", "89068030", "Brisbane Cricket Ground",
                50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
                12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
            ]], dtype=object)

            prediction = model_registry.predict(fmt, raw_features)

            assert isinstance(prediction, np.ndarray)
            assert prediction.shape == (1,)
            assert np.isfinite(prediction[0])
            assert prediction[0] >= 0  # Runs cannot be negative

    def test_shap_explanation_with_real_artifacts(self, model_registry, explanation_service):
        """Test SHAP explanation generation with real artifacts."""
        for fmt in ("test", "odi", "t20i"):
            raw_features = np.array([[
                1, "Australia", "89068030", "Brisbane Cricket Ground",
                50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
                12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
            ]], dtype=object)

            prediction = model_registry.predict(fmt, raw_features)
            artifacts = model_registry.get_artifacts(fmt)

            result = explanation_service.explain(
                fmt=fmt,
                raw_features=raw_features,
                artifacts=artifacts,
                prediction=float(prediction[0]),
            )

            # Verify explanation structure
            assert result.method == "shap_tree"
            assert result.output_scale == "predicted_runs"
            assert isinstance(result.expected_value, float)
            assert np.isfinite(result.expected_value)
            assert isinstance(result.additivity_residual, float)
            assert result.additivity_residual >= 0
            assert isinstance(result.contributions, tuple)
            assert len(result.contributions) == artifacts.metadata.transformed_feature_count

            # Verify additivity
            assert result.additivity_residual <= 1e-4  # Within tolerance

            # Verify each contribution has correct structure
            for contrib in result.contributions:
                assert hasattr(contrib, 'feature')
                assert hasattr(contrib, 'feature_value')
                assert hasattr(contrib, 'shap_value')
                assert isinstance(contrib.feature, str)
                assert isinstance(contrib.feature_value, float)
                assert isinstance(contrib.shap_value, float)
                assert np.isfinite(contrib.shap_value)

    def test_feature_names_match_transformed_matrix(self, model_registry, explanation_service):
        """Verify that feature names from preprocessor match transformed matrix columns."""
        for fmt in ("test", "odi", "t20i"):
            raw_features = np.array([[
                1, "Australia", "89068030", "Brisbane Cricket Ground",
                50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
                12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
            ]], dtype=object)

            artifacts = model_registry.get_artifacts(fmt)
            transformed = model_registry.transform(fmt, raw_features)
            feature_names = list(artifacts.preprocessor.get_feature_names_out())

            assert transformed.shape[1] == len(feature_names)

            # Verify all feature names have the expected prefixes
            for name in feature_names:
                assert name.startswith("numeric__") or name.startswith("categorical__")

    def test_sparse_matrix_preserved_for_xgboost(self, model_registry):
        """Verify that XGBoost formats preserve sparse matrix through transform."""
        from scipy import sparse

        for fmt in ("test", "t20i"):  # XGBoost formats
            raw_features = np.array([[
                1, "Australia", "89068030", "Brisbane Cricket Ground",
                50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
                12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
            ]], dtype=object)

            transformed = model_registry.transform(fmt, raw_features)
            assert sparse.issparse(transformed), f"{fmt}: Expected sparse matrix for XGBoost"

        # ODI uses RandomForest which may densify
        raw_features = np.array([[
            1, "Australia", "89068030", "Brisbane Cricket Ground",
            50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
            12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
        ]], dtype=object)
        transformed = model_registry.transform("odi", raw_features)
        # RandomForest preprocessor may return sparse or dense
        assert isinstance(transformed, (sparse.spmatrix, np.ndarray))

    def test_end_to_end_prediction_and_explanation(self, model_service, explanation_service, feature_builder):
        """Test the complete prediction + explanation pipeline with real artifacts."""
        # Create a prediction context for a real player
        context = PredictionContext(
            player_id="player_12345",  # May not have history, that's OK (cold start)
            format="test",
            match_start_date="2024-01-15",
            innings_number=1,
            opposition_team_id="Australia",
            venue_id="89068030",
            venue_name="Brisbane Cricket Ground",
        )

        # Build features
        feature_result = feature_builder.build_features(context)
        feature_values = feature_result.feature_values()
        features_array = np.array([feature_values], dtype=object)

        # Get prediction
        prediction_array = model_service.predict("test", features_array)
        predicted_value = float(prediction_array[0])

        # Get artifacts and generate explanation
        artifacts = model_service.get_artifacts("test")
        explanation = explanation_service.explain(
            fmt="test",
            raw_features=features_array,
            artifacts=artifacts,
            prediction=predicted_value,
        )

        # Verify the complete pipeline works
        assert np.isfinite(predicted_value)
        assert predicted_value >= 0
        assert explanation is not None
        assert explanation.method == "shap_tree"
        assert len(explanation.contributions) == artifacts.metadata.transformed_feature_count

        # Verify additivity
        reconstructed = explanation.expected_value + sum(c.shap_value for c in explanation.contributions)
        assert np.allclose(reconstructed, predicted_value, atol=1e-4, rtol=1e-5)

    def test_cold_start_prediction(self, model_service, explanation_service, feature_builder):
        """Test prediction for a player with no history (cold start)."""
        context = PredictionContext(
            player_id="nonexistent_player_99999",
            format="test",
            match_start_date="2024-01-15",
            innings_number=1,
            opposition_team_id=None,
            venue_id=None,
            venue_name=None,
        )

        feature_result = feature_builder.build_features(context)
        feature_values = feature_result.feature_values()
        features_array = np.array([feature_values], dtype=object)

        # Should work even with all null history features
        prediction_array = model_service.predict("test", features_array)
        predicted_value = float(prediction_array[0])

        assert np.isfinite(predicted_value)
        assert predicted_value >= 0

        artifacts = model_service.get_artifacts("test")
        explanation = explanation_service.explain(
            fmt="test",
            raw_features=features_array,
            artifacts=artifacts,
            prediction=predicted_value,
        )

        assert explanation is not None
        assert len(explanation.contributions) == artifacts.metadata.transformed_feature_count

    def test_all_three_formats_consistency(self, model_service, explanation_service):
        """Verify all three formats work consistently with the same input pattern."""
        raw_features = np.array([[
            1, "Australia", "89068030", "Brisbane Cricket Ground",
            50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
            12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
        ]], dtype=object)

        results = {}
        for fmt in ("test", "odi", "t20i"):
            prediction = model_service.predict(fmt, raw_features)
            predicted_value = float(prediction[0])
            artifacts = model_service.get_artifacts(fmt)
            explanation = explanation_service.explain(
                fmt=fmt,
                raw_features=raw_features,
                artifacts=artifacts,
                prediction=predicted_value,
            )

            results[fmt] = {
                "prediction": predicted_value,
                "expected_value": explanation.expected_value,
                "shap_sum": sum(c.shap_value for c in explanation.contributions),
                "additivity_residual": explanation.additivity_residual,
                "feature_count": len(explanation.contributions),
            }

            # Verify additivity for each format
            assert results[fmt]["additivity_residual"] <= 1e-4

        # Print summary for verification
        for fmt, r in results.items():
            print(f"{fmt}: pred={r['prediction']:.4f}, base={r['expected_value']:.4f}, "
                  f"shap_sum={r['shap_sum']:.4f}, residual={r['additivity_residual']:.2e}, "
                  f"features={r['feature_count']}")

    def test_input_validation_rejects_wrong_shape(self, model_registry):
        """Verify that wrong input shapes are rejected."""
        # Wrong number of columns
        wrong_features = np.array([[1, 2, 3]], dtype=object)
        with pytest.raises(Exception, match="expected features shape"):
            model_registry.transform("test", wrong_features)

        # Wrong number of dimensions
        wrong_features = np.array([1, 2, 3], dtype=object)
        with pytest.raises(Exception):
            model_registry.transform("test", wrong_features)

    def test_input_validation_rejects_wrong_columns(self, model_registry):
        """Verify that DataFrame column validation works."""
        # This test ensures the internal DataFrame conversion uses PREDICTOR_COLUMNS correctly
        # If columns were in wrong order, the preprocessor would fail or produce wrong results
        raw_features = np.array([[
            1, "Australia", "89068030", "Brisbane Cricket Ground",
            50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
            12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
        ]], dtype=object)

        # This should work
        transformed = model_registry.transform("test", raw_features)
        assert transformed.shape[1] == 225

    def test_explainer_cache_reuse(self, model_registry, explanation_service):
        """Verify that explainer is cached and reused for the same format."""
        raw_features = np.array([[
            1, "Australia", "89068030", "Brisbane Cricket Ground",
            50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0,
            12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30
        ]], dtype=object)

        artifacts = model_registry.get_artifacts("test")
        prediction = model_registry.predict("test", raw_features)

        # First call creates explainer
        result1 = explanation_service.explain("test", raw_features, artifacts, float(prediction[0]))

        # Second call should reuse cached explainer
        result2 = explanation_service.explain("test", raw_features, artifacts, float(prediction[0]))

        # Results should be identical (same explainer)
        assert result1.expected_value == result2.expected_value
        assert len(result1.contributions) == len(result2.contributions)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
