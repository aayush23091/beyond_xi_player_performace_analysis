from __future__ import annotations

from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

STATISTICS_PROJECTION = {
    "_id": False,
    "source_table": False,
    "source_snapshot": False,
    "refreshed_at": False,
}

STATISTICS_SORTS = {
    "player_career_statistics": [("super_over", ASCENDING)],
    "player_format_statistics": [("super_over", ASCENDING)],
    "player_yearly_statistics": [
        ("year", ASCENDING),
        ("format", ASCENDING),
        ("super_over", ASCENDING),
    ],
    "player_opposition_statistics": [
        ("format", ASCENDING),
        ("opposition", ASCENDING),
        ("super_over", ASCENDING),
    ],
    "player_venue_statistics": [
        ("format", ASCENDING),
        ("venue_id", ASCENDING),
        ("venue", ASCENDING),
        ("super_over", ASCENDING),
    ],
}


async def list_player_statistics(
    database: AsyncDatabase[dict[str, Any]],
    *,
    player_id: str,
    source_table: str,
    format_filter: str | None,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {
        "source_table": source_table,
        "player_id": player_id,
    }
    if format_filter is not None:
        query["format"] = format_filter

    cursor = (
        database["player_statistics"]
        .find(query, STATISTICS_PROJECTION)
        .sort(STATISTICS_SORTS[source_table])
    )
    return [document async for document in cursor]
