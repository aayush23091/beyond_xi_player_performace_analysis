from __future__ import annotations

from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

# Career statistics are the authoritative source for aggregate player metrics.
# The ``all`` format record rolls up every format, so it is the only record
# used for career totals -- this avoids double counting across formats.
# Super-over records are separate supplementary records and are excluded.
CAREER_SOURCE_TABLE = "player_career_statistics"
FORMAT_SOURCE_TABLE = "player_format_statistics"
CAREER_FORMAT_ALL = "all"

PLAYER_PROJECTION = {
    "_id": False,
    "player_id": True,
    "source_names": True,
}

STATISTICS_PROJECTION = {
    "_id": False,
    "source_table": False,
    "source_snapshot": False,
    "refreshed_at": False,
}


async def get_players_by_ids(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
) -> list[dict[str, Any]]:
    """Fetch player identities for multiple canonical IDs in one query.

    Results are returned in an unspecified order; callers must re-order by the
    requested sequence using ``player_id``.
    """
    cursor = database["players"].find(
        {"player_id": {"$in": player_ids}}, PLAYER_PROJECTION
    )
    return [document async for document in cursor]


async def list_player_statistics_batch(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
    source_table: str,
    format_filter: str | None,
) -> list[dict[str, Any]]:
    """Fetch statistics for multiple players in one query.

    Only non-super-over records are returned, so each player contributes at
    most one record for the requested source table and format.
    """
    query: dict[str, Any] = {
        "source_table": source_table,
        "player_id": {"$in": player_ids},
        "super_over": False,
    }
    if format_filter is not None:
        query["format"] = format_filter

    cursor = (
        database["player_statistics"]
        .find(query, STATISTICS_PROJECTION)
        .sort([("player_id", 1)])
    )
    return [document async for document in cursor]
