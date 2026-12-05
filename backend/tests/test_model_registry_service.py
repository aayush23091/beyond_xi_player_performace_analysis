from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import joblib
import numpy as np
import pytest
from scipy import sparse
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from app.core.config import Settings
from app.services.model_registry import ModelRegistryService, get_model_registry_service


class DummyPreprocessor:
    def __init__(self, n_features_out: int = 10):
        self.n_features_out = n_features_out

    def transform(self, X):
        return sparse.csr_matrix(np.ones((X.shape[0], self.n_features_out)))


def _make_test_registry(artifact_root: Path, formats: list[str] = None) -> dict:
    formats = formats or ["test", "odi", "t20i"]
    selected = {}
    for fmt in formats:
        model_path = artifact_root / f"{fmt}" / "artifacts" / "model.joblib"
        preproc_path = artifact_root / f"{fmt}" / "artifacts" / "preprocessor.joblib"
        model_path.parent.mkdir(parents=True, exist_ok=True)

        if fmt == "odi":
            model = RandomForestRegressor(n_estimators=10, random_state=42)
        else:
            model = XGBRegressor(n_estimators=10, random_state=42, verbosity=0)

        preprocessor = DummyPreprocessor(n_features_out=10 if fmt == "test" else 20)

        joblib.dump(model, model_path)
        joblib.dump(preprocessor, preproc_path)

        import hashlib

        def _compute_sha256(path: Path) -> str:
            h = hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(8192), b""):
                    h.update(chunk)
            return h.hexdigest()

        model_sha = _compute_sha256(model_path)
        preproc_sha = _compute_sha256(preproc_path)

        selected[fmt] = {
            "artifact": str(model_path.relative_to(artifact_root)),
            "artifact_sha256": model_sha,
            "preprocessing_artifact": str(preproc_path.relative_to(artifact_root)),
            "preprocessing_artifact_sha256": preproc_sha,
            "model_type": "sklearn.ensemble.RandomForestRegressor"
            if fmt == "odi"
            else "xgboost.XGBRegressor",
            "model_version": "2026-12-04",
            "raw_predictor_columns": [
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
            ],
            "transformed_feature_count": 10 if fmt == "test" else 20,
            "feature_schema_version": "prediction_features.v1",
            "training_period": {"start": "2020-01-01", "end": "2023-01-01"},
        }

    return {
        "registry_version": 1,
        "feature_schema_version": "prediction_features.v1",
        "feature_schema_sha256": "bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca",
        "runtime_compatibility": {
            "status": "workspace_observed_not_deployment_verified",
            "python": "3.13.5",
            "scikit_learn": "1.8.0",
            "xgboost": "3.4.1",
            "shap": "0.54.1",
            "joblib": "1.5.3",
            "numpy": "2.4.6",
            "pandas": "3.0.3",
            "pyarrow": "26.0.1",
        },
        "selected_models": selected,
    }


def test_model_registry_service_initialize_success():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        metadata = service.initialize(settings)

        assert set(metadata.keys()) == {"test", "odi", "t20i"}
        assert service.is_ready()
        assert service.list_formats() == ("test", "odi", "t20i")


def test_model_registry_service_initialize_failure():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry_path = artifact_root / "model_registry.json"

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        with pytest.raises(Exception):
            service.initialize(settings)
        assert not service.is_ready()


def test_model_registry_service_shutdown():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        service.initialize(settings)
        assert service.is_ready()

        service.shutdown()
        assert not service.is_ready()


def test_model_registry_service_get_metadata():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        service.initialize(settings)

        meta = service.get_metadata("test")
        assert meta.format == "test"
        assert meta.model_type == "xgboost.XGBRegressor"

        with pytest.raises(Exception, match="not available"):
            service.get_metadata("invalid")


def test_model_registry_service_get_model_info():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        service.initialize(settings)

        info = service.get_model_info()
        assert set(info.keys()) == {"test", "odi", "t20i"}
        for fmt in ["test", "odi", "t20i"]:
            assert "model_type" in info[fmt]
            assert "model_version" in info[fmt]
            assert "artifact_sha256" in info[fmt]
            assert "preprocessing_artifact_sha256" in info[fmt]
            assert "transformed_feature_count" in info[fmt]
            assert "training_period" in info[fmt]

        service.shutdown()
        assert service.get_model_info() == {}


def test_model_registry_service_transform():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        service.initialize(settings)

        features = np.ones((1, 24))
        transformed = service.transform("test", features)
        assert sparse.issparse(transformed)
        assert transformed.shape[1] == 10

        with pytest.raises(Exception, match="not ready"):
            service2 = ModelRegistryService()
            service2.transform("test", features)


def test_model_registry_service_predict():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"
        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        service = ModelRegistryService()
        service.initialize(settings)

        features = np.ones((1, 24))
        pred = service.predict("test", features)
        assert isinstance(pred, np.ndarray)
        assert pred.shape == (1,)
        assert np.isfinite(pred[0])

        with pytest.raises(Exception, match="not ready"):
            service2 = ModelRegistryService()
            service2.predict("test", features)


def test_get_model_registry_service_singleton():
    service1 = get_model_registry_service()
    service2 = get_model_registry_service()
    assert service1 is service2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
