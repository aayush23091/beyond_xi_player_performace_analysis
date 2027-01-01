from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.comparison import SavedComparisonResponse
from app.schemas.predictions import PredictionHistoryItem


class DashboardAccount(BaseModel):
    """The authenticated user's own account summary.

    Deliberately excludes ``_id``, ``password_hash`` and every other internal
    identity/storage field: the dashboard identifies the caller by token, so
    no user identifier needs to leave the server.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str
    email: str
    role: Literal["user", "admin"]
    created_at: datetime | None = None


class DashboardPersonalSummary(BaseModel):
    """Owner-scoped activity counts for the authenticated user.

    Every count is derived from MongoDB count/aggregation over records owned
    by the caller. Data shared by the platform as a whole is never mixed in.
    """

    model_config = ConfigDict(extra="forbid")

    total_active_predictions: int = 0
    total_favorites: int = 0
    total_saved_comparisons: int = 0


class DashboardPredictionFormatDistribution(BaseModel):
    """Active prediction counts per format, always including all three keys.

    Expired and anonymous predictions are excluded upstream by the owner-scoped
    aggregation; absent formats are reported as ``0`` rather than omitted.
    """

    model_config = ConfigDict(extra="forbid")

    test: int = 0
    odi: int = 0
    t20i: int = 0


class DashboardRecentFavorite(BaseModel):
    """One recently added favorite player.

    ``created_at`` is the stored favorite timestamp. There is no separate
    activity timestamp, so none is invented. ``player_name`` is ``None`` when
    the player record is missing or carries no source name.
    """

    model_config = ConfigDict(extra="forbid")

    player_id: str
    player_name: str | None = None
    created_at: datetime


class DashboardRecentActivity(BaseModel):
    """The user's most recent activity, newest first, at most 5 per category."""

    model_config = ConfigDict(extra="forbid")

    recent_predictions: list[PredictionHistoryItem] = Field(default_factory=list)
    recent_favorites: list[DashboardRecentFavorite] = Field(default_factory=list)
    recent_comparisons: list[SavedComparisonResponse] = Field(default_factory=list)


class DashboardResponse(BaseModel):
    """Contract for ``GET /api/v1/users/me/dashboard``.

    Only personal metrics are returned. Platform-wide statistics remain on the
    public ``GET /api/v1/overview`` endpoint and are never mixed in here.
    """

    model_config = ConfigDict(extra="forbid")

    account: DashboardAccount
    personal_summary: DashboardPersonalSummary
    prediction_format_distribution: DashboardPredictionFormatDistribution
    recent_activity: DashboardRecentActivity
