from __future__ import annotations

from typing import Literal, Optional

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


MatchFormat = Literal["test", "odi", "t20i"]
PredictionHistoryFormat = Literal["all", "test", "odi", "t20i"]


class PredictionRequest(BaseModel):
    player_id: str = Field(..., min_length=1, description="Exact Cricsheet player ID")
    format: MatchFormat
    match_start_date: str = Field(
        ..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="ISO 8601 calendar date (YYYY-MM-DD)"
    )
    innings_number: int = Field(..., ge=1, description="One-based innings number in the match")
    opposition_team_id: Optional[str] = Field(
        None, min_length=1, description="Exact source opposition team name"
    )
    venue_id: Optional[str] = Field(None, min_length=1, description="Exact source venue ID")
    venue_name: Optional[str] = Field(None, min_length=1, description="Exact source venue name")

    @field_validator("match_start_date")
    @classmethod
    def _validate_match_start_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    class Config:
        json_schema_extra = {
            "example": {
                "player_id": "player-123",
                "format": "odi",
                "match_start_date": "2026-12-10",
                "innings_number": 1,
                "opposition_team_id": "Australia",
                "venue_id": "venue-456",
                "venue_name": "Melbourne Cricket Ground",
            }
        }


class ModelProvenance(BaseModel):
    model_type: str
    model_version: str
    artifact_sha256: str
    feature_schema_version: str


class FeatureProvenance(BaseModel):
    source_revision: int
    history_cutoff_exclusive: str
    prior_format_innings: int


class SHAPContribution(BaseModel):
    feature: str
    feature_value: float
    shap_value: float


class SHAPExplanation(BaseModel):
    method: str
    output_scale: str
    expected_value: float
    additivity_residual: float
    contributions: list[SHAPContribution]


class PredictionResponse(BaseModel):
    prediction_id: str
    player_id: str
    format: MatchFormat
    predicted_runs: float
    generated_at: str
    model: ModelProvenance
    feature_provenance: FeatureProvenance
    explanation_status: Literal["available", "unavailable"]
    explanation_error_code: Optional[str] = None
    explanation: Optional[SHAPExplanation] = None

    class Config:
        json_schema_extra = {
            "example": {
                "prediction_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                "player_id": "player-123",
                "format": "odi",
                "predicted_runs": 34.6,
                "generated_at": "2026-12-04T15:15:00Z",
                "model": {
                    "model_type": "sklearn.ensemble.RandomForestRegressor",
                    "model_version": "2026-12-04",
                    "artifact_sha256": "c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917",
                    "feature_schema_version": "prediction_features.v1",
                },
                "feature_provenance": {
                    "source_revision": 1,
                    "history_cutoff_exclusive": "2026-12-10",
                    "prior_format_innings": 18,
                },
                "explanation_status": "available",
                "explanation_error_code": None,
                "explanation": {
                    "method": "shap_tree",
                    "output_scale": "predicted_runs",
                    "expected_value": 27.1,
                    "additivity_residual": 0.00001,
                    "contributions": [
                        {
                            "feature": "numeric__runs_mean_last_5",
                            "feature_value": 34.2,
                            "shap_value": 3.8,
                        }
                    ],
                },
            }
        }


class PredictionHistoryItem(BaseModel):
    """One persisted prediction as exposed in a user's personal history.

    Only fields that exist in the stored prediction document are returned.
    Internal fields (raw ``_id``, ``user_id``, model/provenance details,
    SHAP explanation, feature schema hashes) are never part of this contract.
    """

    prediction_id: str
    player_id: str
    player_name: Optional[str] = None
    format: MatchFormat
    match_start_date: str
    innings_number: int
    opposition_team_id: Optional[str] = None
    venue_id: Optional[str] = None
    venue_name: Optional[str] = None
    predicted_runs: float
    generated_at: datetime
    expires_at: datetime


class PredictionHistorySummary(BaseModel):
    """Dashboard-compatible summary of the user's active predictions."""

    active_predictions: int
    format_distribution: dict[str, int] = Field(default_factory=dict)
    recent_predictions: list[PredictionHistoryItem] = Field(default_factory=list)


class PredictionHistoryResponse(BaseModel):
    items: list[PredictionHistoryItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: PredictionHistorySummary
