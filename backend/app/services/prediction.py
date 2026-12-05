from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

import numpy as np

from app.data.parquet_catalog import ParquetCatalog
from app.data.model_loader import ModelMetadata, ModelRegistryError
from app.repositories.predictions import (
    PredictionRepository,
    PredictionRepositoryError,
    PredictionWriteError,
)
from app.services.model_registry import ModelRegistryService
from app.services.prediction_features import (
    BUILDER_VERSION,
    FeatureResult,
    PredictionContext,
    PredictionFeatureBuilder,
    PredictionFeatureError,
    PredictionValidationError,
)

logger = logging.getLogger(__name__)


class PredictionServiceError(Exception):
    """Base error for the prediction service."""


class PredictionContextError(PredictionServiceError, ValueError):
    """The prediction context failed validation."""


class UnsupportedFormatError(PredictionServiceError, ValueError):
    """The requested format is not supported or has no loaded model."""


class FeatureBuilderError(PredictionServiceError):
    """Feature building failed."""


class ModelRegistryUnavailableError(PredictionServiceError):
    """Model registry is not ready or format not available."""


class PreprocessingError(PredictionServiceError):
    """Model preprocessing failed."""


class InferenceError(PredictionServiceError):
    """Model inference failed."""


class InvalidPredictionOutputError(PredictionServiceError):
    """Model produced non-finite or invalid prediction."""


class PersistenceError(PredictionServiceError):
    """MongoDB persistence failed."""


@dataclass(frozen=True)
class PredictionResult:
    """Structured result of a successful prediction with persistence."""

    prediction_id: str
    player_id: str
    format: str
    match_start_date: date
    innings_number: int
    opposition_team_id: str | None
    venue_id: str | None
    venue_name: str | None
    predicted_runs: float
    generated_at: datetime
    model_type: str
    model_version: str
    artifact_sha256: str
    preprocessing_artifact_sha256: str
    feature_schema_version: str
    feature_schema_sha256: str
    source_snapshot_id: str
    history_cutoff_exclusive: date
    builder_version: str
    history_innings_considered: int


class PredictionService:
    """Application-level prediction service.

    Orchestrates feature building, model inference, and persistence for a
    single-innings batting runs prediction. Uses dependency injection for
    testability without global mutable state.
    """

    def __init__(
        self,
        catalog: ParquetCatalog,
        model_service: ModelRegistryService,
        repository: PredictionRepository,
    ) -> None:
        if not isinstance(catalog, ParquetCatalog):
            raise PredictionServiceError("catalog must be a ParquetCatalog instance")
        if not isinstance(model_service, ModelRegistryService):
            raise PredictionServiceError("model_service must be a ModelRegistryService instance")
        if not isinstance(repository, PredictionRepository):
            raise PredictionServiceError("repository must be a PredictionRepository instance")

        self._catalog = catalog
        self._model_service = model_service
        self._repository = repository
        self._feature_builder = PredictionFeatureBuilder(catalog)

    def predict(self, context: PredictionContext) -> PredictionResult:
        """Execute a full prediction: build features, infer, persist, return result.

        The result is returned only after the prediction document has been
        acknowledged by MongoDB. Any failure in feature building, inference,
        validation, or persistence raises an application-level error.
        """
        if not self._model_service.is_ready():
            raise ModelRegistryUnavailableError("Model registry not ready")

        if context.format not in self._model_service.list_formats():
            raise UnsupportedFormatError(
                f"Format {context.format!r} not available in model registry"
            )

        try:
            feature_result = self._feature_builder.build_features(context)
        except PredictionValidationError as e:
            raise PredictionContextError(str(e)) from e
        except PredictionFeatureError as e:
            raise FeatureBuilderError(str(e)) from e

        feature_values = feature_result.feature_values()
        features_array = np.array([feature_values], dtype=object)

        model_meta: ModelMetadata
        try:
            model_meta = self._model_service.get_metadata(context.format)
        except ModelRegistryError as e:
            raise ModelRegistryUnavailableError(str(e)) from e

        try:
            prediction_array = self._model_service.predict(context.format, features_array)
        except ModelRegistryError as e:
            if "non-finite" in str(e).lower():
                raise InvalidPredictionOutputError(str(e)) from e
            raise InferenceError(str(e)) from e
        except Exception as e:
            raise InferenceError(f"Model inference failed: {type(e).__name__}") from e

        if prediction_array.size == 0:
            raise InvalidPredictionOutputError("Model produced empty prediction")

        predicted_value = float(prediction_array[0])
        if not np.isfinite(predicted_value):
            raise InvalidPredictionOutputError(
                f"Model produced non-finite prediction: {predicted_value}"
            )

        generated_at = datetime.now(timezone.utc)
        prediction_id = str(uuid.uuid4())

        provenance = feature_result.provenance
        history_cutoff = date.fromisoformat(provenance["history_cutoff_exclusive"])

        prediction_doc = {
            "prediction_id": prediction_id,
            "player_id": context.player_id,
            "format": context.format,
            "match_start_date": context.match_start_date.isoformat()
            if isinstance(context.match_start_date, date)
            else context.match_start_date,
            "innings_number": context.innings_number,
            "opposition_team_id": context.opposition_team_id,
            "venue_id": context.venue_id,
            "venue_name": context.venue_name,
            "predicted_runs": predicted_value,
            "generated_at": generated_at,
            "model_type": model_meta.model_type,
            "model_version": model_meta.model_version,
            "artifact_sha256": model_meta.artifact_sha256,
            "preprocessing_artifact_sha256": model_meta.preprocessing_artifact_sha256,
            "feature_schema_version": model_meta.feature_schema_version,
            "feature_schema_sha256": "bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca",
            "source_snapshot_id": provenance["snapshot_id"],
            "history_cutoff_exclusive": history_cutoff,
            "builder_version": provenance["builder_version"],
            "history_innings_considered": provenance["history_innings_considered"],
        }

        try:
            self._repository.insert_prediction(prediction_doc)
        except PredictionWriteError as e:
            raise PersistenceError(f"MongoDB write failed: {e}") from e
        except PredictionRepositoryError as e:
            raise PersistenceError(f"MongoDB error: {e}") from e

        return PredictionResult(
            prediction_id=prediction_id,
            player_id=context.player_id,
            format=context.format,
            match_start_date=context.match_start_date
            if isinstance(context.match_start_date, date)
            else date.fromisoformat(context.match_start_date),
            innings_number=context.innings_number,
            opposition_team_id=context.opposition_team_id,
            venue_id=context.venue_id,
            venue_name=context.venue_name,
            predicted_runs=predicted_value,
            generated_at=generated_at,
            model_type=model_meta.model_type,
            model_version=model_meta.model_version,
            artifact_sha256=model_meta.artifact_sha256,
            preprocessing_artifact_sha256=model_meta.preprocessing_artifact_sha256,
            feature_schema_version=model_meta.feature_schema_version,
            feature_schema_sha256="bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca",
            source_snapshot_id=provenance["snapshot_id"],
            history_cutoff_exclusive=history_cutoff,
            builder_version=provenance["builder_version"],
            history_innings_considered=provenance["history_innings_considered"],
        )