from __future__ import annotations

import logging
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.players import (
    get_player as get_player_document,
    list_ranked_players,
    ranking_source,
)
from app.schemas.players import (
    DEFAULT_SORT_BY,
    SORT_BY_BY_CATEGORY,
    PlayerCategory,
    PlayerDirectoryFormat,
    PlayerDirectoryItem,
    PlayerDirectoryResponse,
    PlayerProfileMetadata,
    PlayerRankingStatistics,
    PlayerResponse,
    PlayerSortOrder,
)

logger = logging.getLogger(__name__)

# Maps the public sort field names to the stored statistic field used for
# ranking. Values are read directly from the stored records; rates already
# exist as ``*_average``/``*_strike_rate``/``*_economy_rate`` in the schema.
SORT_METRIC_FIELDS: dict[str, dict[str, str]] = {
    "batting": {
        "runs": "batting_runs",
        "average": "batting_average",
        "strike_rate": "batting_strike_rate",
        "innings": "batting_innings",
        "matches": "matches",
    },
    "bowling": {
        "wickets": "bowling_wickets",
        "average": "bowling_average",
        "economy_rate": "bowling_economy_rate",
        "strike_rate": "bowling_strike_rate",
        "innings": "bowling_innings",
        "matches": "matches",
    },
}


class PlayerDataUnavailableError(Exception):
    pass


class PlayerQueryError(Exception):
    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


def _profile_from_document(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "country": document.get("country"),
        "date_of_birth": document.get("date_of_birth"),
        "playing_role": document.get("playing_role"),
        "batting_style": document.get("batting_style"),
        "bowling_style": document.get("bowling_style"),
        "profile_source": document.get("profile_source"),
        "profile_source_id": document.get("profile_source_id"),
        "profile_verified_at": document.get("profile_verified_at"),
        "photo_url": document.get("photo_url"),
        "photo_source": document.get("photo_source"),
        "photo_source_url": document.get("photo_source_url"),
        "photo_license": document.get("photo_license"),
        "photo_license_url": document.get("photo_license_url"),
        "photo_attribution": document.get("photo_attribution"),
        "photo_description": document.get("photo_description"),
        "photo_verified_at": document.get("photo_verified_at"),
    }


def resolve_sort(
    category: PlayerCategory,
    sort_by: str | None,
) -> str:
    """Return the validated public sort field for a category.

    ``sort_by`` defaults to the category default (``runs`` for batting,
    ``wickets`` for bowling). Unknown or cross-category fields are rejected.
    """
    resolved = sort_by or DEFAULT_SORT_BY[category]
    if resolved not in SORT_BY_BY_CATEGORY[category]:
        allowed = ", ".join(SORT_BY_BY_CATEGORY[category])
        raise PlayerQueryError(
            f"invalid sort_by '{resolved}' for category '{category}'; "
            f"allowed: {allowed}"
        )
    return resolved


async def list_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    search: str | None,
    limit: int,
    offset: int,
    category: PlayerCategory,
    format_filter: PlayerDirectoryFormat,
    sort_by: str | None,
    sort_order: PlayerSortOrder,
) -> PlayerDirectoryResponse:
    """List players ranked by the selected discipline and format.

    Sorting always happens in MongoDB before pagination. The ranking metric
    comes from ``player_career_statistics`` for ``format=all`` and from
    ``player_format_statistics`` for a specific format; the two sources are
    never mixed.
    """
    try:
        resolved_sort = resolve_sort(category, sort_by)
    except PlayerQueryError:
        raise

    normalized_search = search.strip() if search else None
    metric_field = SORT_METRIC_FIELDS[category][resolved_sort]
    source_table, source_format = ranking_source(format_filter)
    direction = 1 if sort_order == "asc" else DESCENDING

    try:
        documents, total_items = await list_ranked_players(
            database,
            search=normalized_search or None,
            limit=limit,
            offset=offset,
            source_table=source_table,
            format_filter=source_format,
            metric_field=metric_field,
            direction=direction,
        )
    except PyMongoError as error:
        logger.warning(
            "Player directory query failed (%s)",
            type(error).__name__,
        )
        raise PlayerDataUnavailableError from error

    items: list[PlayerDirectoryItem] = []
    for document in documents:
        profile = _profile_from_document(document)
        items.append(
            PlayerDirectoryItem(
                player_id=document["player_id"],
                source_names=document.get("source_names") or [],
                **profile,
                rank=document.get("rank"),
                ranking=PlayerRankingStatistics(
                    metric=resolved_sort,
                    value=document.get("ranking_value"),
                ),
            )
        )

    return PlayerDirectoryResponse(
        items=items,
        total_items=total_items,
        limit=limit,
        offset=offset,
        category=category,
        format=format_filter,
        sort_by=resolved_sort,
        sort_order=sort_order,
    )


async def get_player(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> PlayerResponse | None:
    try:
        document = await get_player_document(database, player_id)
    except PyMongoError as error:
        logger.warning(
            "Player detail query failed (%s)",
            type(error).__name__,
        )
        raise PlayerDataUnavailableError from error

    if document is None:
        return None
    return PlayerResponse.model_validate(document)


def profile_metadata_for(document: dict[str, Any]) -> PlayerProfileMetadata:
    return PlayerProfileMetadata(
        country=document.get("country"),
        date_of_birth=document.get("date_of_birth"),
        playing_role=document.get("playing_role"),
        batting_style=document.get("batting_style"),
        bowling_style=document.get("bowling_style"),
    )
