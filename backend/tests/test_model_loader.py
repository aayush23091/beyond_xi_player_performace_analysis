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

from app.core.config import PROJECT_ROOT, Settings
from app.data.model_loader import (
    ModelRegistry,
    ModelRegistryError,
    ArtifactLoadError,
    ChecksumMismatchError,
    UnsafePathError,
    LoadedArtifacts,
    ModelMetadata,
    SUPPORTED_MODEL_CLASSES,
    _compute_sha256,
    _resolve_safe_path,
    _validate_registry_structure,
    _verify_checksums,
    _load_artifacts,
    _validate_loaded_artifacts,
)


class DummyPreprocessor:
    def __init__(self, n_features_out: int = 10):
        self.n_features_out = n_features_out

    def transform(self, X):
        return sparse.csr_matrix(np.ones((X.shape[0], self.n_features_out)))


class DummyPreprocessorDense:
    def __init__(self, n_features_out: int = 10):
        self.n_features_out = n_features_out

    def transform(self, X):
        return np.ones((X.shape[0], self.n_features_out))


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


def test_compute_sha256():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"test content")
        path = Path(f.name)
    try:
        sha = _compute_sha256(path)
        assert len(sha) == 64
        assert sha == hashlib.sha256(b"test content").hexdigest()
    finally:
        path.unlink()


def test_resolve_safe_path_within_root():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "subdir").mkdir()
        (root / "subdir" / "file.txt").write_text("test")
        resolved = _resolve_safe_path(root, "subdir/file.txt")
        assert resolved == (root / "subdir" / "file.txt").resolve()


def test_resolve_safe_path_escapes_root():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        outside = Path(tmpdir).parent / "outside.txt"
        outside.write_text("test")
        try:
            _resolve_safe_path(root, f"../{outside.name}")
            pytest.fail("Expected UnsafePathError")
        except UnsafePathError:
            pass
        finally:
            outside.unlink(missing_ok=True)


def test_validate_registry_structure_valid():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        _validate_registry_structure(registry)


def test_validate_registry_structure_invalid_version():
    registry = {
        "registry_version": 2,
        "feature_schema_version": "prediction_features.v1",
        "feature_schema_sha256": "bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca",
        "selected_models": {},
    }
    with pytest.raises(ModelRegistryError, match="Unsupported registry version"):
        _validate_registry_structure(registry)


def test_validate_registry_structure_missing_format():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root, formats=["test", "odi"])
        with pytest.raises(ModelRegistryError, match="Missing format in registry: t20i"):
            _validate_registry_structure(registry)


def test_validate_registry_structure_invalid_model_type():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry["selected_models"]["test"]["model_type"] = "unsupported.Model"
        with pytest.raises(ModelRegistryError, match="unsupported model type"):
            _validate_registry_structure(registry)


def test_validate_registry_structure_wrong_feature_count():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry["selected_models"]["test"]["raw_predictor_columns"] = ["a", "b"]
        with pytest.raises(ModelRegistryError, match="expected 24 raw predictor columns"):
            _validate_registry_structure(registry)


def test_verify_checksums_success():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        resolved = _verify_checksums(artifact_root, selected)
        assert set(resolved.keys()) == {"test", "odi", "t20i"}
        for fmt in ["test", "odi", "t20i"]:
            assert resolved[fmt][0].exists()
            assert resolved[fmt][1].exists()


def test_verify_checksums_mismatch():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        selected["test"]["artifact_sha256"] = "0" * 64
        with pytest.raises(ChecksumMismatchError, match="checksum mismatch"):
            _verify_checksums(artifact_root, selected)


def test_verify_checksums_missing_artifact():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        selected["test"]["artifact"] = "nonexistent/model.joblib"
        with pytest.raises(ArtifactLoadError, match="not found"):
            _verify_checksums(artifact_root, selected)


def test_load_artifacts_success():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        resolved = _verify_checksums(artifact_root, selected)
        loaded = _load_artifacts(resolved, selected)
        assert set(loaded.keys()) == {"test", "odi", "t20i"}
        for fmt in ["test", "odi", "t20i"]:
            assert isinstance(loaded[fmt], LoadedArtifacts)
            assert loaded[fmt].metadata.format == fmt
            assert hasattr(loaded[fmt].model, "predict")
            assert hasattr(loaded[fmt].preprocessor, "transform")


def test_load_artifacts_type_mismatch():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        selected["test"]["model_type"] = "sklearn.ensemble.RandomForestRegressor"
        resolved = _verify_checksums(artifact_root, selected)
        with pytest.raises(ArtifactLoadError, match="does not match registry"):
            _load_artifacts(resolved, selected)


def test_validate_loaded_artifacts_success():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        resolved = _verify_checksums(artifact_root, selected)
        loaded = _load_artifacts(resolved, selected)
        _validate_loaded_artifacts(loaded)


def test_validate_loaded_artifacts_missing_transform():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        resolved = _verify_checksums(artifact_root, selected)
        loaded = _load_artifacts(resolved, selected)
        loaded["test"] = LoadedArtifacts(
            model=loaded["test"].model,
            preprocessor=object(),
            metadata=loaded["test"].metadata,
        )
        with pytest.raises(ArtifactLoadError, match="missing 'transform' method"):
            _validate_loaded_artifacts(loaded)


def test_validate_loaded_artifacts_missing_predict():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        selected = registry["selected_models"]
        resolved = _verify_checksums(artifact_root, selected)
        loaded = _load_artifacts(resolved, selected)
        loaded["test"] = LoadedArtifacts(
            model=object(),
            preprocessor=loaded["test"].preprocessor,
            metadata=loaded["test"].metadata,
        )
        with pytest.raises(ArtifactLoadError, match="missing 'predict' method"):
            _validate_loaded_artifacts(loaded)


def test_model_registry_load_and_cache():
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

        model_registry = ModelRegistry(settings)
        metadata = model_registry.load()

        assert set(metadata.keys()) == {"test", "odi", "t20i"}
        assert model_registry.is_loaded()

        metadata2 = model_registry.load()
        assert metadata2 is metadata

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

        model_registry = ModelRegistry(settings)
        artifacts = model_registry.get_artifacts("test")
        assert isinstance(artifacts, LoadedArtifacts)
        assert artifacts.metadata.format == "test"

        with pytest.raises(ModelRegistryError, match="Format not available"):
            model_registry.get_artifacts("invalid")


def test_model_registry_transform_preserves_sparse():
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

        model_registry = ModelRegistry(settings)
        model_registry.load()

        features = np.ones((1, 24))
        transformed = model_registry.transform("test", features)
        assert sparse.issparse(transformed)
        assert transformed.shape[1] == 10


def test_model_registry_transform_dense():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"

        test_preproc_path = artifact_root / "test" / "artifacts" / "preprocessor.joblib"
        joblib.dump(DummyPreprocessorDense(n_features_out=10), test_preproc_path)
        registry["selected_models"]["test"]["preprocessing_artifact_sha256"] = _compute_sha256(test_preproc_path)

        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        model_registry = ModelRegistry(settings)
        model_registry.load()

        features = np.ones((1, 24))
        transformed = model_registry.transform("test", features)
        assert isinstance(transformed, np.ndarray)
        assert transformed.shape[1] == 10


def test_model_registry_predict_finite():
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

        model_registry = ModelRegistry(settings)
        model_registry.load()

        features = np.ones((1, 24))
        pred = model_registry.predict("test", features)
        assert isinstance(pred, np.ndarray)
        assert pred.shape == (1,)
        assert np.isfinite(pred[0])


def test_model_registry_predict_non_finite_raises():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root)
        registry_path = artifact_root / "model_registry.json"

        class BadModel:
            def predict(self, X):
                return np.array([np.nan])

        test_model_path = artifact_root / "test" / "artifacts" / "model.joblib"
        joblib.dump(BadModel(), test_model_path)
        registry["selected_models"]["test"]["artifact_sha256"] = _compute_sha256(test_model_path)

        with registry_path.open("w") as f:
            json.dump(registry, f)

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        model_registry = ModelRegistry(settings)
        model_registry.load()

        features = np.ones((1, 24))
        with pytest.raises(ArtifactLoadError, match="non-finite predictions"):
            model_registry.predict("test", features)


def test_model_registry_missing_registry_file():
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

        model_registry = ModelRegistry(settings)
        with pytest.raises(ModelRegistryError, match="Registry not found"):
            model_registry.load()


def test_model_registry_invalid_json():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry_path = artifact_root / "model_registry.json"
        registry_path.write_text("invalid json")

        settings = Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="test",
            beyond_xi_env="test",
            ml_artifact_root=artifact_root,
            model_registry_path=registry_path,
        )

        model_registry = ModelRegistry(settings)
        with pytest.raises(ModelRegistryError, match="Invalid JSON"):
            model_registry.load()


def test_model_registry_get_before_load():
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

        model_registry = ModelRegistry(settings)
        with pytest.raises(ModelRegistryError, match="Registry not loaded"):
            model_registry.get_artifacts("test")
        with pytest.raises(ModelRegistryError, match="Registry not loaded"):
            model_registry.get_metadata("test")


def test_model_registry_list_formats():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        registry = _make_test_registry(artifact_root, formats=["test", "odi"])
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

        model_registry = ModelRegistry(settings)
        assert model_registry.list_formats() == ("test", "odi", "t20i")

        model_registry.load()
        assert model_registry.list_formats() == ("test", "odi", "t20i")


def test_ml_artifact_root_default_is_project_root():
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="test",
    )
    assert settings.ml_artifact_root == PROJECT_ROOT


def test_ml_artifact_root_env_override(monkeypatch: pytest.MonkeyPatch):
    custom = Path(tempfile.mkdtemp()) / "custom" / "artifacts"
    monkeypatch.setenv("ML_ARTIFACT_ROOT", str(custom))
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="test",
    )
    assert settings.ml_artifact_root == custom


def test_real_artifacts_resolve_under_default_root():
    settings = Settings(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_database="test",
    )
    expected = {
        "odi/model": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "odi"
        / "artifacts"
        / "random_forest.joblib",
        "odi/preprocessor": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "odi"
        / "artifacts"
        / "preprocessor.joblib",
        "t20i/model": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "t20i"
        / "artifacts"
        / "xgboost.joblib",
        "t20i/preprocessor": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "t20i"
        / "artifacts"
        / "preprocessor.joblib",
        "test/model": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "test"
        / "artifacts"
        / "xgboost.joblib",
        "test/preprocessor": PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "ml_models"
        / "test"
        / "artifacts"
        / "preprocessor.joblib",
    }
    relative = {
        "odi/model": "data/processed/model_experiments/ml_models/odi/artifacts/random_forest.joblib",
        "odi/preprocessor": "data/processed/model_experiments/ml_models/odi/artifacts/preprocessor.joblib",
        "t20i/model": "data/processed/model_experiments/ml_models/t20i/artifacts/xgboost.joblib",
        "t20i/preprocessor": "data/processed/model_experiments/ml_models/t20i/artifacts/preprocessor.joblib",
        "test/model": "data/processed/model_experiments/ml_models/test/artifacts/xgboost.joblib",
        "test/preprocessor": "data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib",
    }
    for label in expected:
        resolved = _resolve_safe_path(settings.ml_artifact_root, relative[label])
        assert resolved == expected[label], f"{label}: {resolved} != {expected[label]}"
        assert resolved.exists(), f"{label}: resolved artifact does not exist: {resolved}"


def test_real_artifacts_checksums_match_registry():
    import json

    registry_path = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "explainability"
        / "model_registry.json"
    )
    with registry_path.open("r") as f:
        registry = json.load(f)
    selected = registry["selected_models"]
    resolved = _verify_checksums(PROJECT_ROOT, selected)
    assert set(resolved.keys()) == {"odi", "t20i", "test"}
    for fmt, (model_path, preproc_path) in resolved.items():
        assert model_path.exists()
        assert preproc_path.exists()


def test_loaded_model_type_validation_accepts_sklearn_actual_module():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        model_path = artifact_root / "odi" / "artifacts" / "model.joblib"
        preproc_path = artifact_root / "odi" / "artifacts" / "preprocessor.joblib"
        model_path.parent.mkdir(parents=True)
        joblib.dump(RandomForestRegressor(n_estimators=5, random_state=42), model_path)
        joblib.dump(DummyPreprocessor(), preproc_path)
        registry = _make_test_registry(artifact_root, formats=["odi"])
        # Registry strings use the historical module path; the installed sklearn
        # loads RandomForestRegressor from sklearn.ensemble._forest instead.
        registry["selected_models"]["odi"]["model_type"] = (
            "sklearn.ensemble.RandomForestRegressor"
        )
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
        model_registry = ModelRegistry(settings)
        model_registry.load()
        assert model_registry.get_artifacts("odi").model is not None


def test_loaded_model_type_validation_accepts_xgboost_actual_module():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        model_path = artifact_root / "test" / "artifacts" / "model.joblib"
        preproc_path = artifact_root / "test" / "artifacts" / "preprocessor.joblib"
        model_path.parent.mkdir(parents=True)
        joblib.dump(XGBRegressor(n_estimators=5, random_state=42, verbosity=0), model_path)
        joblib.dump(DummyPreprocessor(), preproc_path)
        registry = _make_test_registry(artifact_root, formats=["test"])
        registry["selected_models"]["test"]["model_type"] = "xgboost.XGBRegressor"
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
        model_registry = ModelRegistry(settings)
        model_registry.load()
        assert model_registry.get_artifacts("test").model is not None


def test_loaded_model_type_validation_rejects_unexpected_module():
    class RandomForestRegressor:  # wrong module, right class name
        def predict(self, X):
            return np.zeros((1,))

    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        model_path = artifact_root / "odi" / "artifacts" / "model.joblib"
        preproc_path = artifact_root / "odi" / "artifacts" / "preprocessor.joblib"
        model_path.parent.mkdir(parents=True)
        joblib.dump(RandomForestRegressor(), model_path)
        joblib.dump(DummyPreprocessor(), preproc_path)
        registry = _make_test_registry(artifact_root, formats=["odi"])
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
        model_registry = ModelRegistry(settings)
        with pytest.raises(ArtifactLoadError, match="not an allowed implementation module"):
            model_registry.load()


def test_loaded_model_type_validation_rejects_wrong_class_name():
    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = Path(tmpdir)
        model_path = artifact_root / "odi" / "artifacts" / "model.joblib"
        preproc_path = artifact_root / "odi" / "artifacts" / "preprocessor.joblib"
        model_path.parent.mkdir(parents=True)
        joblib.dump(XGBRegressor(n_estimators=5, random_state=42, verbosity=0), model_path)
        joblib.dump(DummyPreprocessor(), preproc_path)
        registry = _make_test_registry(artifact_root, formats=["odi"])
        registry["selected_models"]["odi"]["model_type"] = (
            "sklearn.ensemble.RandomForestRegressor"
        )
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
        model_registry = ModelRegistry(settings)
        with pytest.raises(ArtifactLoadError, match="does not match registry"):
            model_registry.load()


def test_loaded_model_type_validation_rejects_wrong_estimator_type():
    class NotARegressor:
        def predict(self, X):
            return np.zeros((1,))

    original_base = SUPPORTED_MODEL_CLASSES["RandomForestRegressor"]["base_type"]
    SUPPORTED_MODEL_CLASSES["RandomForestRegressor"]["base_type"] = NotARegressor
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact_root = Path(tmpdir)
            model_path = artifact_root / "odi" / "artifacts" / "model.joblib"
            preproc_path = artifact_root / "odi" / "artifacts" / "preprocessor.joblib"
            model_path.parent.mkdir(parents=True)
            joblib.dump(RandomForestRegressor(n_estimators=5, random_state=42), model_path)
            joblib.dump(DummyPreprocessor(), preproc_path)
            registry = _make_test_registry(artifact_root, formats=["odi"])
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
            model_registry = ModelRegistry(settings)
            with pytest.raises(ArtifactLoadError, match="is not an instance of"):
                model_registry.load()
    finally:
        SUPPORTED_MODEL_CLASSES["RandomForestRegressor"]["base_type"] = original_base


def test_model_metadata_fields():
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

        model_registry = ModelRegistry(settings)
        model_registry.load()

        meta = model_registry.get_metadata("test")
        assert isinstance(meta, ModelMetadata)
        assert meta.format == "test"
        assert meta.model_type == "xgboost.XGBRegressor"
        assert meta.model_version == "2026-12-04"
        assert len(meta.artifact_sha256) == 64
        assert len(meta.preprocessing_artifact_sha256) == 64
        assert len(meta.raw_predictor_columns) == 24
        assert meta.transformed_feature_count == 10
        assert meta.feature_schema_version == "prediction_features.v1"
        assert meta.training_period_start == "2020-01-01"
        assert meta.training_period_end == "2023-01-01"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
