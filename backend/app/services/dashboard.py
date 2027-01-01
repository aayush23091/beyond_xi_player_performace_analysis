"""Personal dashboard composition service.

This module only *composes* existing owner-scoped functionality:

* active prediction count + format distribution come from
  ``PredictionRepository`` (the same queries the history endpoint uses);
* recent predictions come from ``app.services.prediction_history``;
* favorites come from ``FavoriteRepository``;
* saved comparisons come from ``app.services.saved_comparisons``.

No query here reads a whole collection: counts are MongoDB counts and one
group aggregation, each recent list is a ``limit(5)`` query, and player names
are resolved in a single batch lookup. Platform-wide statistics are not part of
this response -- they stay on the public ``/api/v1/overview`` endpoint.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.repositories.comparisons import ComparisonRepository
from app.repositories.favorites import FavoriteRepository
from app.repositories.player_comparison import get_players_by_ids
from app.repositories.predictions import (
    PredictionReadError,
    PredictionRepository,
)
from app.schemas.dashboard import (
    DashboardAccount,
    DashboardPersonalSummary,
    DashboardPredictionFormatDistribution,
    DashboardRecentActivity,
    DashboardRecentFavorite,
    DashboardResponse,
)
from app.services.prediction_history import (
    RECENT_PREDICTIONS_LIMIT,
    PredictionHistoryUnavailableError,
    get_recent_predictions,
)
from app.services.saved_comparisons import (
    RECENT_COMPARISONS_LIMIT,
    SavedComparisonUnavailableError,
    list_recent_comparisons,
)

logger = logging.getLogger(__name__)

RECENT_FAVORITES_LIMIT = 6
# The dashboard surfaces at most five entries per category.
DASHBOARD_RECENT_LIMIT = 5

# Ordered so the response always presents test, odi, t20i.
PREDICTION_FORMATS: tuple[str, ...] = ("test", "odi", "t20i")


class DashboardUnavailableError(Exception):
    """Raised when dashboard data cannot be read and should map to a 503."""


def _as_utc(value: Any) -> datetime | None:
    """Return an aware UTC datetime for a stored BSON date, else ``None``."""
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _build_account(user: dict[str, Any]) -> DashboardAccount:
    """Project the authenticated user into the account contract.

    ``current_user`` is the raw user document (including ``password_hash``);
    only the four whitelisted fields are copied, so no hash or internal
    identifier can reach the response.
    """
    created_at = _as_utc(user.get("created_at"))
    return DashboardAccount(
        full_name=str(user.get("full_name") or ""),
        email=str(user.get("email") or ""),
        role="admin" if user.get("role") == "admin" else "user",
        created_at=created_at,
    )


async def _resolve_display_names(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
) -> dict[str, str | None]:
    """Resolve display names for ``player_ids`` in a single batch query.

    Missing player records and lookup failures degrade to ``None`` names so a
    missing player never fails the dashboard.
    """
    unique_ids = list(dict.fromkeys(player_ids))
    if not unique_ids:
        return {}
    try:
        documents = await get_players_by_ids(database, unique_ids)
    except PyMongoError as error:
        logger.warning(
            "Dashboard player name lookup failed (%s)",
            type(error).__name__,
        )
        return {}
    names: dict[str, str | None] = {}
    for document in documents:
        source_names = document.get("source_names") or []
        names[document["player_id"]] = source_names[0] if source_names else None
    return names


def _to_recent_favorites(
    documents: list[dict[str, Any]],
    name_map: dict[str, str | None],
) -> list[DashboardRecentFavorite]:
    favorites: list[DashboardRecentFavorite] = []
    for document in documents:
        created_at = _as_utc(document.get("created_at"))
        if created_at is None:
            # Without a stored timestamp the entry cannot be ordered or
            # presented honestly; skip rather than invent a timestamp.
            continue
        player_id = document.get("player_id")
        if not player_id:
            continue
        favorites.append(
            DashboardRecentFavorite(
                player_id=str(player_id),
                player_name=name_map.get(player_id),
                created_at=created_at,
            )
        )
        if len(favorites) == DASHBOARD_RECENT_LIMIT:
            break
    return favorites


async def get_dashboard(
    database: AsyncDatabase[dict[str, Any]],
    *,
    current_user: dict[str, Any],
    now: datetime | None = None,
) -> DashboardResponse:
    """Build the authenticated user's personal dashboard.

    Ownership is taken exclusively from ``current_user['_id']`` -- the caller
    never supplies a user identifier -- so every count and recent-activity
    entry is scoped to the token's owner. Anonymous predictions store
    ``user_id: null`` and can never match an owner-scoped query.
    """
    user_id = current_user.get("_id")
    normalized_now = now or datetime.now(timezone.utc)

    predictions = PredictionRepository(database)
    favorites = FavoriteRepository(database)
    comparisons = ComparisonRepository(database)

    try:
        total_active_predictions = await predictions.count_active(
            user_id, now=normalized_now
        )
        format_counts = await predictions.format_distribution(
            user_id, now=normalized_now
        )
        total_favorites = await favorites.count_by_user(user_id)
        total_saved_comparisons = await comparisons.count_by_user(user_id)
        recent_favorite_documents = await favorites.list_recent_by_user(
            user_id, limit=RECENT_FAVORITES_LIMIT
        )
    except PredictionReadError as error:
        logger.warning(
            "Dashboard prediction metrics failed (%s)", type(error).__name__
        )
        raise DashboardUnavailableError from error
    except PyMongoError as error:
        logger.warning(
            "Dashboard favorites metrics failed (%s)", type(error).__name__
        )
        raise DashboardUnavailableError from error

    try:
        recent_predictions = await get_recent_predictions(
            database,
            user_id=user_id,
            limit=min(RECENT_PREDICTIONS_LIMIT, DASHBOARD_RECENT_LIMIT),
            now=normalized_now,
        )
        recent_comparisons = await list_recent_comparisons(
            database,
            user_id=user_id,
            limit=min(RECENT_COMPARISONS_LIMIT, DASHBOARD_RECENT_LIMIT),
        )
    except PredictionHistoryUnavailableError as error:
        raise DashboardUnavailableError from error
    except SavedComparisonUnavailableError as error:
        raise DashboardUnavailableError from error

    favorite_player_ids = [
        str(document["player_id"])
        for document in recent_favorite_documents
        if document.get("player_id")
    ]
    favorite_name_map = await _resolve_display_names(
        database, favorite_player_ids
    )

    distribution = DashboardPredictionFormatDistribution(
        **{
            fmt: int(format_counts.get(fmt, 0))
            for fmt in PREDICTION_FORMATS
        }
    )

    return DashboardResponse(
        account=_build_account(current_user),
        personal_summary=DashboardPersonalSummary(
            total_active_predictions=int(total_active_predictions),
            total_favorites=int(total_favorites),
            total_saved_comparisons=int(total_saved_comparisons),
        ),
        prediction_format_distribution=distribution,
        recent_activity=DashboardRecentActivity(
            recent_predictions=recent_predictions,
            recent_favorites=_to_recent_favorites(
                recent_favorite_documents, favorite_name_map
            ),
            recent_comparisons=recent_comparisons,
        ),
    )
