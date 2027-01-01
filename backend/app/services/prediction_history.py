from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.repositories.player_comparison import get_players_by_ids
from app.repositories.predictions import (
    PredictionReadError,
    PredictionRepository,
)
from app.schemas.predictions import (
    PredictionHistoryItem,
    PredictionHistoryResponse,
    PredictionHistorySummary,
)

logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
RECENT_PREDICTIONS_LIMIT = 5


class PredictionHistoryUnavailableError(Exception):
    """Raised when prediction history cannot be read and should be a 503."""


def _as_utc(value: Any) -> datetime | None:
    """Return an aware UTC datetime for a stored BSON date, else ``None``.

    MongoDB returns naive datetimes unless the client is tz-aware; the
    application always stores UTC, so a naive value is interpreted as UTC.
    """
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


async def _resolve_player_names(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
) -> dict[str, str | None]:
    """Resolve current display names, tolerating missing player records."""
    unique_ids = list(dict.fromkeys(player_ids))
    if not unique_ids:
        return {}
    try:
        documents = await get_players_by_ids(database, unique_ids)
    except PyMongoError as error:
        logger.warning(
            "Prediction history player name lookup failed (%s)",
            type(error).__name__,
        )
        return {}
    names: dict[str, str | None] = {}
    for document in documents:
        source_names = document.get("source_names") or []
        names[document["player_id"]] = source_names[0] if source_names else None
    return names


def _to_history_item(
    document: dict[str, Any],
    name_map: dict[str, str | None],
) -> PredictionHistoryItem | None:
    generated_at = _as_utc(document.get("generated_at"))
    expires_at = _as_utc(document.get("expires_at"))
    if generated_at is None or expires_at is None:
        # A record without usable timestamps cannot be ordered or expiry-
        # checked; skip it rather than emitting an invalid item.
        return None
    player_id = document.get("player_id")
    return PredictionHistoryItem(
        prediction_id=str(document["prediction_id"]),
        player_id=str(player_id),
        player_name=name_map.get(player_id),
        format=document["format"],
        match_start_date=str(document.get("match_start_date")),
        innings_number=int(document.get("innings_number", 1)),
        opposition_team_id=document.get("opposition_team_id"),
        venue_id=document.get("venue_id"),
        venue_name=document.get("venue_name"),
        predicted_runs=float(document["predicted_runs"]),
        generated_at=generated_at,
        expires_at=expires_at,
    )


async def get_recent_predictions(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
    limit: int = RECENT_PREDICTIONS_LIMIT,
    now: datetime | None = None,
) -> list[PredictionHistoryItem]:
    """Return the ``limit`` newest active predictions for ``user_id``.

    Reuses the owner-scoped, expiry-filtered, newest-first repository query
    and the same player-name resolution as the full history listing, so the
    dashboard's recent list is a prefix of the paged history. Anonymous
    predictions (``user_id: null``) can never match.
    """
    normalized_now = now or datetime.now(timezone.utc)
    repository = PredictionRepository(database)
    try:
        documents, _ = await repository.list_history(
            user_id,
            limit=limit,
            offset=0,
            format_filter=None,
            now=normalized_now,
        )
    except PredictionReadError as error:
        raise PredictionHistoryUnavailableError from error

    player_ids = [
        document.get("player_id")
        for document in documents
        if document.get("player_id")
    ]
    name_map = await _resolve_player_names(database, player_ids)

    items: list[PredictionHistoryItem] = []
    for document in documents:
        item = _to_history_item(document, name_map)
        if item is not None:
            items.append(item)
    return items


async def get_prediction_history(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: Any,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    format_filter: str | None = None,
    now: datetime | None = None,
) -> PredictionHistoryResponse:
    """Return a page of the authenticated user's active prediction history.

    All queries are owner-scoped on the stored ``user_id`` derived from the
    token, exclude expired records (``expires_at > now``) regardless of TTL
    cleanup timing, and never include anonymous predictions.
    """
    normalized_now = now or datetime.now(timezone.utc)
    repository = PredictionRepository(database)

    offset = (page - 1) * page_size
    try:
        documents, total = await repository.list_history(
            user_id,
            limit=page_size,
            offset=offset,
            format_filter=format_filter,
            now=normalized_now,
        )
        active_predictions = await repository.count_active(user_id, now=normalized_now)
        distribution = await repository.format_distribution(
            user_id, now=normalized_now
        )
        recent_documents, _ = await repository.list_history(
            user_id,
            limit=RECENT_PREDICTIONS_LIMIT,
            offset=0,
            format_filter=None,
            now=normalized_now,
        )
    except PredictionReadError as error:
        raise PredictionHistoryUnavailableError from error

    player_ids = [
        document.get("player_id")
        for document in [*documents, *recent_documents]
        if document.get("player_id")
    ]
    name_map = await _resolve_player_names(database, player_ids)

    items: list[PredictionHistoryItem] = []
    for document in documents:
        item = _to_history_item(document, name_map)
        if item is not None:
            items.append(item)

    recent: list[PredictionHistoryItem] = []
    for document in recent_documents:
        item = _to_history_item(document, name_map)
        if item is not None:
            recent.append(item)

    total_pages = math.ceil(total / page_size) if page_size else 0

    return PredictionHistoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        summary=PredictionHistorySummary(
            active_predictions=active_predictions,
            format_distribution=distribution,
            recent_predictions=recent,
        ),
    )
