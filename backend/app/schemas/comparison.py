from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.player_statistics import StatisticFormat


class SavedComparisonCreateRequest(BaseModel):
    """Request body for saving a comparison.

    ``user_id`` is deliberately not part of the contract: ownership is
    derived exclusively from the authenticated user. Unknown fields are
    rejected so a client cannot smuggle ``user_id`` into the document.
    """

    model_config = ConfigDict(extra="forbid")

    format: StatisticFormat = "all"
    player_ids: list[str] = Field(
        ...,
        min_length=2,
        max_length=5,
        description="2-5 unique canonical player IDs, in selection order.",
    )
    label: str | None = Field(
        default=None,
        max_length=80,
        description="Optional user-provided label for the saved comparison.",
    )


class SavedComparisonPlayer(BaseModel):
    player_id: str
    name: str | None


class SavedComparisonResponse(BaseModel):
    id: str
    format: StatisticFormat
    player_ids: list[str]
    players: list[SavedComparisonPlayer]
    label: str | None
    created_at: datetime
    updated_at: datetime


class SavedComparisonListResponse(BaseModel):
    items: list[SavedComparisonResponse]
    total: int
