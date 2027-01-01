from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps.auth import get_optional_current_user
from app.data.parquet_catalog import (
    ParquetCacheError,
    get_parquet_catalog,
)
from app.data.model_loader import ModelMetadata, ModelRegistryError
from app.db.mongodb import get_database
from app.repositories.predictions import PredictionRepository, parse_user_object_id
from app.schemas.predictions import (
    MatchFormat,
    ModelProvenance,
    FeatureProvenance,
    PredictionRequest,
    PredictionResponse,
    SHAPExplanation,
)
from app.services.explanation import SHAPExplanationResult
from app.services.model_registry import ModelRegistryService, get_model_registry_service
from app.services.players import PlayerDataUnavailableError, get_player
from app.services.prediction import (
    FeatureBuilderError,
    InferenceError,
    InvalidPredictionOutputError,
    ModelRegistryUnavailableError,
    PersistenceError,
    PredictionContextError,
    PredictionResult,
    PredictionService,
    UnsupportedFormatError,
)
from app.services.prediction_features import (
    PredictionContext,
    PredictionFeatureError,
    PredictionValidationError,
)


router = APIRouter(prefix="/predictions", tags=["predictions"])


def _build_prediction_context(request: PredictionRequest) -> PredictionContext:
    match_start_date = date.fromisoformat(request.match_start_date)
    return PredictionContext(
        player_id=request.player_id,
        format=request.format,
        match_start_date=match_start_date,
        innings_number=request.innings_number,
        opposition_team_id=request.opposition_team_id,
        venue_id=request.venue_id,
        venue_name=request.venue_name,
    )


def _result_to_response(result: PredictionResult) -> PredictionResponse:
    explanation = None
    if result.explanation is not None:
        explanation = SHAPExplanation(
            method=result.explanation.method,
            output_scale=result.explanation.output_scale,
            expected_value=result.explanation.expected_value,
            additivity_residual=result.explanation.additivity_residual,
            contributions=[
                {
                    "feature": c.feature,
                    "feature_value": c.feature_value,
                    "shap_value": c.shap_value,
                }
                for c in result.explanation.contributions
            ],
        )

    return PredictionResponse(
        prediction_id=result.prediction_id,
        player_id=result.player_id,
        format=result.format,
        predicted_runs=result.predicted_runs,
        generated_at=result.generated_at.isoformat().replace("+00:00", "Z"),
        model=ModelProvenance(
            model_type=result.model_type,
            model_version=result.model_version,
            artifact_sha256=result.artifact_sha256,
            feature_schema_version=result.feature_schema_version,
        ),
        feature_provenance=FeatureProvenance(
            source_revision=1,
            history_cutoff_exclusive=result.history_cutoff_exclusive.isoformat(),
            prior_format_innings=result.history_innings_considered,
        ),
        explanation_status=result.explanation_status,
        explanation_error_code=result.explanation_error_code,
        explanation=explanation,
    )


@router.post(
    "",
    response_model=PredictionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"description": "Supplied bearer token is invalid or expired"},
        404: {"description": "Player not found"},
        409: {"description": "No compatible model or feature schema for the requested format"},
        422: {"description": "Invalid prediction context"},
        500: {"description": "Prediction inference or persistence failure"},
        503: {"description": "Required dependency (model, data, or database) unavailable"},
    },
)
async def create_prediction(
    request: PredictionRequest,
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
    current_user: Annotated[
        dict[str, Any] | None, Depends(get_optional_current_user)
    ] = None,
) -> PredictionResponse:
    try:
        catalog = get_parquet_catalog()
    except ParquetCacheError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Feature data unavailable",
        ) from error

    try:
        model_service = get_model_registry_service()
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model registry unavailable",
        ) from error

    try:
        player = await get_player(database, request.player_id)
    except PlayerDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Player data unavailable",
        ) from error
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        )

    repository = PredictionRepository(database)
    service = PredictionService(catalog, model_service, repository)

    context = _build_prediction_context(request)

    # Ownership comes exclusively from the validated bearer token; anonymous
    # requests (no token) keep their existing behavior with no owner.
    owner_id = (
        parse_user_object_id(current_user["_id"])
        if current_user is not None
        else None
    )

    try:
        service.validate_forward_only(context)
    except PredictionValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    try:
        result = await service.predict(context, user_id=owner_id)
    except PredictionContextError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except UnsupportedFormatError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except FeatureBuilderError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Feature construction failed",
        ) from error
    except ModelRegistryUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model registry unavailable",
        ) from error
    except InferenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Model inference failed",
        ) from error
    except InvalidPredictionOutputError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid prediction output",
        ) from error
    except PersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Prediction persistence failed",
        ) from error

    return _result_to_response(result)
