from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np

from app.data.parquet_catalog import ParquetCatalog
from app.data.model_loader import LoadedArtifacts, ModelMetadata, ModelRegistryError
from app.repositories.predictions import (
    PredictionRepository,
    PredictionRepositoryError,
    PredictionWriteError,
)
from app.services.explanation import (
    SHAPExplanationResult,
    SHAPExplanationService,
    ExplanationError,
    UnsupportedModelError,
    SHAPCalculationError,
    AdditivityValidationError,
    get_explanation_service,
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


class ExplanationUnavailableError(PredictionServiceError):
    """SHAP explanation could not be generated."""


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
    explanation_status: str
    explanation_error_code: str | None
    explanation: SHAPExplanationResult | None


class PredictionService:
    """Application-level prediction service.

    Orchestrates feature building, model inference, SHAP explanation,
    and persistence for a single-innings batting runs prediction.
    Uses dependency injection for testability without global mutable state.
    """

    def __init__(
        self,
        catalog: ParquetCatalog,
        model_service: ModelRegistryService,
        repository: PredictionRepository,
        explanation_service: SHAPExplanationService | None = None,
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
        self._explanation_service = explanation_service or get_explanation_service()

    def validate_forward_only(self, context: PredictionContext) -> None:
        """Enforce the approved forward-only date contract for a request.

        Delegates to the feature builder. The API layer calls this before
        running a prediction so that a start date on or before the latest fully
        ingested source match end date is rejected with the established
        validation error (HTTP 422). Raises ``PredictionValidationError`` on
        violation or when the source date metadata is missing/invalid.
        """
        self._feature_builder.validate_forward_only(context)

    def build_prediction(
        self,
        context: PredictionContext,
        user_id: Any = None,
    ) -> tuple[PredictionResult, dict[str, Any]]:
        """Synchronous CPU-bound stage: build features, infer, explain, document.

        Does NOT persist to MongoDB. Returns the result and the persistable
        prediction document. Model inference and SHAP execution run here and are
        expected to be executed off the application event loop (e.g. via
        ``asyncio.to_thread``) by the caller.

        ``user_id`` is the authenticated owner's MongoDB ``_id`` (already
        normalized by the route via ``parse_user_object_id``) or ``None`` for
        an anonymous prediction. It is never derived from the request body.

        Any failure in feature building, inference, or validation raises an
        application-level error. Explanation failures are recorded in the result
        with status "unavailable" and do not fail the prediction.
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

        # Generate SHAP explanation
        explanation_status = "unavailable"
        explanation_error_code: str | None = None
        explanation: SHAPExplanationResult | None = None

        try:
            artifacts: LoadedArtifacts = self._model_service.get_artifacts(context.format)
            explanation = self._explanation_service.explain(
                fmt=context.format,
                raw_features=features_array,
                artifacts=artifacts,
                prediction=predicted_value,
            )
            explanation_status = "available"
            explanation_error_code = None
        except UnsupportedModelError as e:
            explanation_error_code = "unsupported_model"
            logger.warning("SHAP unsupported for format %s: %s", context.format, e)
        except AdditivityValidationError as e:
            explanation_error_code = "shap_additivity_check_failed"
            logger.warning("SHAP additivity check failed for format %s: %s", context.format, e)
        except (SHAPCalculationError, ExplanationError) as e:
            explanation_error_code = "shap_calculation_failed"
            logger.warning("SHAP calculation failed for format %s: %s", context.format, e)
        except Exception as e:
            explanation_error_code = "shap_calculation_failed"
            logger.warning("Unexpected SHAP error for format %s: %s", context.format, e)

        # One consistent creation timestamp for generated_at and expires_at.
        generated_at = datetime.now(timezone.utc)
        expires_at = generated_at + timedelta(days=90)
        prediction_id = str(uuid.uuid4())

        provenance = feature_result.provenance
        history_cutoff = date.fromisoformat(provenance["history_cutoff_exclusive"])

        match_start_date_value = (
            context.match_start_date.isoformat()
            if isinstance(context.match_start_date, date)
            else context.match_start_date
        )

        prediction_doc = {
            "prediction_id": prediction_id,
            "player_id": context.player_id,
            "format": context.format,
            "match_start_date": match_start_date_value,
            "innings_number": context.innings_number,
            "opposition_team_id": context.opposition_team_id,
            "venue_id": context.venue_id,
            "venue_name": context.venue_name,
            "predicted_runs": predicted_value,
            "generated_at": generated_at,
            "expires_at": expires_at,
            "model_type": model_meta.model_type,
            "model_version": model_meta.model_version,
            "artifact_sha256": model_meta.artifact_sha256,
            "preprocessing_artifact_sha256": model_meta.preprocessing_artifact_sha256,
            "feature_schema_version": model_meta.feature_schema_version,
            "feature_schema_sha256": "bdabd277b20d246f1b9689d4a9bf17039ee19b9f7eb92c95758657b89ef73dca",
            "source_snapshot_id": provenance["snapshot_id"],
            # BSON-compatible ISO-8601 date string (YYYY-MM-DD), not a date object.
            "history_cutoff_exclusive": history_cutoff.isoformat(),
            "builder_version": provenance["builder_version"],
            "history_innings_considered": provenance["history_innings_considered"],
            "explanation_status": explanation_status,
            "explanation_error_code": explanation_error_code,
            "explanation": self._serialize_explanation(explanation) if explanation else None,
        }
        # Ownership: authenticated predictions store the user's ObjectId;
        # anonymous predictions store an explicit null so the field is uniform
        # and can be indexed/scanned without a missing-field special case.
        prediction_doc["user_id"] = user_id

        result = PredictionResult(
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
            explanation_status=explanation_status,
            explanation_error_code=explanation_error_code,
            explanation=explanation,
        )
        return result, prediction_doc

    async def predict(
        self, context: PredictionContext, user_id: Any = None
    ) -> PredictionResult:
        """Execute a full prediction asynchronously.

        Orchestrates the synchronous CPU-bound stage (feature building, model
        inference, SHAP) off the application event loop, then persists the
        document by awaiting the async repository directly on the application
        event loop that owns the AsyncMongoClient.

        ``user_id`` optionally associates the persisted document with an
        authenticated owner. Defaults to ``None`` for anonymous predictions.

        The result is returned only after the prediction document has been
        acknowledged by MongoDB. Any failure in feature building, inference,
        validation, or persistence raises an application-level error.
        Explanation failures do not fail the prediction; they are recorded
        in the result with status "unavailable".
        """
        result, document = await asyncio.to_thread(
            self.build_prediction, context, user_id
        )

        try:
            await self._repository.insert_prediction(document)
        except PredictionWriteError as e:
            raise PersistenceError(f"MongoDB write failed: {e}") from e
        except PredictionRepositoryError as e:
            raise PersistenceError(f"MongoDB error: {e}") from e

        return result

    def _serialize_explanation(self, explanation: SHAPExplanationResult) -> dict[str, Any]:
        """Serialize explanation for MongoDB storage."""
        return {
            "method": explanation.method,
            "output_scale": explanation.output_scale,
            "expected_value": explanation.expected_value,
            "additivity_residual": explanation.additivity_residual,
            "contributions": [
                {
                    "feature": c.feature,
                    "feature_value": c.feature_value,
                    "shap_value": c.shap_value,
                }
                for c in explanation.contributions
            ],
        }
