from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.base import RegressorMixin

from app.core.config import Settings

# Import canonical predictor columns from the feature engineering implementation
from prediction_features.engine import PREDICTOR_COLUMNS

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = ("test", "odi", "t20i")
EXPECTED_RAW_FEATURE_COUNT = 24
EXPECTED_FEATURE_SCHEMA_VERSION = "prediction_features.v1"
EXPECTED_FEATURE_SCHEMA_SHA256 = "bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca"
EXPECTED_REGISTRY_VERSION = 1

SUPPORTED_MODEL_TYPES = {
    "sklearn.ensemble.RandomForestRegressor",
    "xgboost.XGBRegressor",
}

SUPPORTED_MODEL_CLASSES = {
    "RandomForestRegressor": {
        "allowed_modules": {"sklearn.ensemble", "sklearn.ensemble._forest"},
        "base_type": RegressorMixin,
    },
    "XGBRegressor": {
        "allowed_modules": {"xgboost.sklearn"},
        "base_type": RegressorMixin,
    },
}


class ModelRegistryError(Exception):
    pass


class ArtifactLoadError(Exception):
    pass


class ChecksumMismatchError(Exception):
    pass


class UnsafePathError(Exception):
    pass


@dataclass(frozen=True)
class ModelMetadata:
    format: str
    model_type: str
    model_version: str
    artifact_sha256: str
    preprocessing_artifact_sha256: str
    raw_predictor_columns: tuple[str, ...]
    transformed_feature_count: int
    feature_schema_version: str
    training_period_start: str
    training_period_end: str


@dataclass(frozen=True)
class LoadedArtifacts:
    model: Any
    preprocessor: Any
    metadata: ModelMetadata


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_safe_path(artifact_root: Path, relative_path: str) -> Path:
    try:
        resolved = (artifact_root / relative_path).resolve()
        artifact_root_resolved = artifact_root.resolve()
        if not resolved.is_relative_to(artifact_root_resolved):
            raise UnsafePathError(
                f"Artifact path escapes configured root: {relative_path}"
            )
        return resolved
    except Exception as e:
        if isinstance(e, UnsafePathError):
            raise
        raise UnsafePathError(f"Invalid artifact path: {relative_path}") from e


def _validate_registry_structure(registry: dict[str, Any]) -> None:
    if registry.get("registry_version") != EXPECTED_REGISTRY_VERSION:
        raise ModelRegistryError(
            f"Unsupported registry version: {registry.get('registry_version')}, "
            f"expected {EXPECTED_REGISTRY_VERSION}"
        )

    if registry.get("feature_schema_version") != EXPECTED_FEATURE_SCHEMA_VERSION:
        raise ModelRegistryError(
            f"Feature schema version mismatch: "
            f"{registry.get('feature_schema_version')} != {EXPECTED_FEATURE_SCHEMA_VERSION}"
        )

    if registry.get("feature_schema_sha256") != EXPECTED_FEATURE_SCHEMA_SHA256:
        raise ModelRegistryError(
            "Feature schema SHA-256 mismatch. Registry may be corrupted or outdated."
        )

    selected = registry.get("selected_models", {})
    if not isinstance(selected, dict):
        raise ModelRegistryError("'selected_models' must be an object")

    for fmt in SUPPORTED_FORMATS:
        if fmt not in selected:
            raise ModelRegistryError(f"Missing format in registry: {fmt}")

        entry = selected[fmt]
        required_fields = [
            "artifact",
            "artifact_sha256",
            "preprocessing_artifact",
            "preprocessing_artifact_sha256",
            "model_type",
            "model_version",
            "raw_predictor_columns",
            "transformed_feature_count",
            "feature_schema_version",
            "training_period",
        ]
        for field in required_fields:
            if field not in entry:
                raise ModelRegistryError(f"Format {fmt}: missing required field '{field}'")

        if entry["model_type"] not in SUPPORTED_MODEL_TYPES:
            raise ModelRegistryError(
                f"Format {fmt}: unsupported model type '{entry['model_type']}'"
            )

        raw_cols = entry["raw_predictor_columns"]
        if not isinstance(raw_cols, list) or len(raw_cols) != EXPECTED_RAW_FEATURE_COUNT:
            raise ModelRegistryError(
                f"Format {fmt}: expected {EXPECTED_RAW_FEATURE_COUNT} raw predictor columns, "
                f"got {len(raw_cols) if isinstance(raw_cols, list) else 'invalid'}"
            )

        if entry["feature_schema_version"] != EXPECTED_FEATURE_SCHEMA_VERSION:
            raise ModelRegistryError(
                f"Format {fmt}: feature schema version mismatch"
            )

        training_period = entry["training_period"]
        if not all(k in training_period for k in ("start", "end")):
            raise ModelRegistryError(f"Format {fmt}: training_period missing start/end")


def _load_registry(registry_path: Path) -> dict[str, Any]:
    try:
        with registry_path.open("r") as f:
            return json.load(f)
    except FileNotFoundError:
        raise ModelRegistryError(f"Registry not found: {registry_path}")
    except json.JSONDecodeError as e:
        raise ModelRegistryError(f"Invalid JSON in registry: {e}")


def _verify_checksums(
    artifact_root: Path, selected: dict[str, Any]
) -> dict[str, tuple[Path, Path]]:
    resolved_paths = {}
    for fmt in SUPPORTED_FORMATS:
        entry = selected[fmt]
        model_path = _resolve_safe_path(artifact_root, entry["artifact"])
        preproc_path = _resolve_safe_path(artifact_root, entry["preprocessing_artifact"])

        if not model_path.exists():
            raise ArtifactLoadError(f"Format {fmt}: model artifact not found: {model_path}")
        if not preproc_path.exists():
            raise ArtifactLoadError(
                f"Format {fmt}: preprocessor artifact not found: {preproc_path}"
            )

        model_sha = _compute_sha256(model_path)
        if model_sha != entry["artifact_sha256"]:
            raise ChecksumMismatchError(
                f"Format {fmt}: model artifact checksum mismatch. "
                f"Expected {entry['artifact_sha256'][:16]}..., got {model_sha[:16]}..."
            )

        preproc_sha = _compute_sha256(preproc_path)
        if preproc_sha != entry["preprocessing_artifact_sha256"]:
            raise ChecksumMismatchError(
                f"Format {fmt}: preprocessor artifact checksum mismatch. "
                f"Expected {entry['preprocessing_artifact_sha256'][:16]}..., "
                f"got {preproc_sha[:16]}..."
            )

        resolved_paths[fmt] = (model_path, preproc_path)
        logger.info(
            "Format %s: checksums verified (model=%s..., preproc=%s...)",
            fmt,
            model_sha[:16],
            preproc_sha[:16],
        )

    return resolved_paths


def _load_artifacts(
    resolved_paths: dict[str, tuple[Path, Path]], selected: dict[str, Any]
) -> dict[str, LoadedArtifacts]:
    loaded = {}
    for fmt in SUPPORTED_FORMATS:
        model_path, preproc_path = resolved_paths[fmt]
        entry = selected[fmt]

        try:
            model = joblib.load(model_path)
            preprocessor = joblib.load(preproc_path)
        except Exception as e:
            raise ArtifactLoadError(f"Format {fmt}: failed to load artifacts: {e}") from e

        model_type_entry = entry["model_type"]
        expected_class_name = model_type_entry.rsplit(".", 1)[-1]
        class_spec = SUPPORTED_MODEL_CLASSES.get(expected_class_name)
        if class_spec is None:
            raise ArtifactLoadError(
                f"Format {fmt}: unsupported model type '{model_type_entry}'"
            )

        loaded_class_name = type(model).__name__
        loaded_module = type(model).__module__
        model_type_name = f"{loaded_module}.{loaded_class_name}"

        if loaded_class_name != expected_class_name:
            raise ArtifactLoadError(
                f"Format {fmt}: loaded model class '{loaded_class_name}' does not match "
                f"registry class '{expected_class_name}'"
            )
        if loaded_module not in class_spec["allowed_modules"]:
            raise ArtifactLoadError(
                f"Format {fmt}: loaded model module '{loaded_module}' is not an allowed "
                f"implementation module for '{expected_class_name}'"
            )
        if not isinstance(model, class_spec["base_type"]):
            raise ArtifactLoadError(
                f"Format {fmt}: loaded model is not an instance of "
                f"{class_spec['base_type'].__name__}"
            )

        loaded[fmt] = LoadedArtifacts(
            model=model,
            preprocessor=preprocessor,
            metadata=ModelMetadata(
                format=fmt,
                model_type=entry["model_type"],
                model_version=entry["model_version"],
                artifact_sha256=entry["artifact_sha256"],
                preprocessing_artifact_sha256=entry["preprocessing_artifact_sha256"],
                raw_predictor_columns=tuple(entry["raw_predictor_columns"]),
                transformed_feature_count=entry["transformed_feature_count"],
                feature_schema_version=entry["feature_schema_version"],
                training_period_start=entry["training_period"]["start"],
                training_period_end=entry["training_period"]["end"],
            ),
        )
        logger.info(
            "Format %s: loaded model (%s) and preprocessor (%s)",
            fmt,
            type(model).__name__,
            type(preprocessor).__name__,
        )

    return loaded


def _validate_loaded_artifacts(loaded: dict[str, LoadedArtifacts]) -> None:
    for fmt, artifacts in loaded.items():
        preprocessor = artifacts.preprocessor
        metadata = artifacts.metadata

        if not hasattr(preprocessor, "transform"):
            raise ArtifactLoadError(
                f"Format {fmt}: preprocessor missing 'transform' method"
            )

        if not hasattr(artifacts.model, "predict"):
            raise ArtifactLoadError(f"Format {fmt}: model missing 'predict' method")

        logger.debug(
            "Format %s: artifact type validation passed", fmt
        )


class ModelRegistry:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._registry: dict[str, Any] | None = None
        self._loaded_artifacts: dict[str, LoadedArtifacts] | None = None
        self._metadata: dict[str, ModelMetadata] | None = None

    def load(self) -> dict[str, ModelMetadata]:
        if self._loaded_artifacts is not None:
            return self._metadata or {}

        logger.info("Loading model registry from %s", self._settings.model_registry_path)

        registry = _load_registry(self._settings.model_registry_path)
        _validate_registry_structure(registry)

        self._registry = registry
        selected = registry["selected_models"]

        resolved_paths = _verify_checksums(self._settings.ml_artifact_root, selected)
        loaded = _load_artifacts(resolved_paths, selected)
        _validate_loaded_artifacts(loaded)

        self._loaded_artifacts = loaded
        self._metadata = {fmt: art.metadata for fmt, art in loaded.items()}

        logger.info("Model registry loaded successfully for formats: %s", list(loaded.keys()))
        return self._metadata

    def get_artifacts(self, fmt: str) -> LoadedArtifacts:
        if self._loaded_artifacts is None:
            raise ModelRegistryError("Registry not loaded. Call load() first.")
        if fmt not in self._loaded_artifacts:
            raise ModelRegistryError(f"Format not available: {fmt}")
        return self._loaded_artifacts[fmt]

    def get_metadata(self, fmt: str) -> ModelMetadata:
        if self._metadata is None:
            raise ModelRegistryError("Registry not loaded. Call load() first.")
        if fmt not in self._metadata:
            raise ModelRegistryError(f"Format not available: {fmt}")
        return self._metadata[fmt]

    def list_formats(self) -> tuple[str, ...]:
        if self._metadata is None:
            return SUPPORTED_FORMATS
        return tuple(self._metadata.keys())

    def is_loaded(self) -> bool:
        return self._loaded_artifacts is not None

    def transform(self, fmt: str, features: np.ndarray) -> sparse.spmatrix | np.ndarray:
        artifacts = self.get_artifacts(fmt)
        # Convert numpy array to DataFrame with canonical predictor columns
        # The fitted ColumnTransformer expects named columns
        if features.ndim != 2 or features.shape[1] != len(PREDICTOR_COLUMNS):
            raise ArtifactLoadError(
                f"Format {fmt}: expected features shape (n_samples, {len(PREDICTOR_COLUMNS)}), "
                f"got {features.shape}"
            )
        features_df = pd.DataFrame(features, columns=PREDICTOR_COLUMNS)
        transformed = artifacts.preprocessor.transform(features_df)
        if not isinstance(transformed, (sparse.spmatrix, np.ndarray)):
            raise ArtifactLoadError(
                f"Format {fmt}: preprocessor returned unexpected type {type(transformed)}"
            )
        return transformed

    def predict(self, fmt: str, features: np.ndarray) -> np.ndarray:
        artifacts = self.get_artifacts(fmt)
        transformed = self.transform(fmt, features)
        prediction = artifacts.model.predict(transformed)
        if not isinstance(prediction, np.ndarray):
            prediction = np.asarray(prediction)
        if not np.all(np.isfinite(prediction)):
            raise ArtifactLoadError(f"Format {fmt}: model produced non-finite predictions")
        return prediction


_model_registry_instance: ModelRegistry | None = None


def get_model_registry() -> ModelRegistry:
    global _model_registry_instance
    if _model_registry_instance is None:
        raise ModelRegistryError("Model registry not initialized")
    return _model_registry_instance


def initialize_model_registry(settings: Settings) -> ModelRegistry:
    global _model_registry_instance
    _model_registry_instance = ModelRegistry(settings)
    _model_registry_instance.load()
    return _model_registry_instance


def shutdown_model_registry() -> None:
    global _model_registry_instance
    if _model_registry_instance is not None:
        _model_registry_instance = None
        logger.info("Model registry shut down")
