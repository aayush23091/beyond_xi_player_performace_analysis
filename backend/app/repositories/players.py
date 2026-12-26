from __future__ import annotations

import re
from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

# Career statistics are the authoritative source for cross-format totals and
# the per-format table for Test/ODI/T20I rankings. This mirrors the comparison
# and overview repositories: super-over records are excluded so a player
# contributes at most one record per (source_table, format).
CAREER_SOURCE_TABLE = "player_career_statistics"
FORMAT_SOURCE_TABLE = "player_format_statistics"
CAREER_FORMAT_ALL = "all"

PLAYER_PROFILE_FIELDS = (
    "country",
    "date_of_birth",
    "playing_role",
    "batting_style",
    "bowling_style",
    "profile_source",
    "profile_source_id",
    "profile_verified_at",
    "photo_url",
    "photo_source",
    "photo_source_url",
    "photo_license",
    "photo_license_url",
    "photo_attribution",
    "photo_description",
    "photo_verified_at",
)

PLAYER_PROJECTION = {
    "_id": False,
    "player_id": True,
    "source_names": True,
    **{field: True for field in PLAYER_PROFILE_FIELDS},
}


def ranking_source(format_filter: str) -> tuple[str, str]:
    """Return ``(source_table, format)`` used for a ranking request."""
    if format_filter == "all":
        return CAREER_SOURCE_TABLE, CAREER_FORMAT_ALL
    return FORMAT_SOURCE_TABLE, format_filter


def _search_query(search: str | None) -> dict[str, Any]:
    if not search:
        return {}
    return {
        "source_names": {
            "$regex": re.escape(search),
            "$options": "i",
        }
    }


def _ranking_stages(
    source_table: str,
    format_filter: str,
    metric_field: str,
    direction: int,
) -> list[dict[str, Any]]:
    """Stages that attach ``ranking_value`` and sort-ranked fields.

    ``ranking_present`` is 1 when the stored metric is a real number and 0
    when it is missing or absent. Sorting on it first keeps players with a
    verified metric ahead of those without, and missing values are never
    coerced to zero.
    """
    return [
        {
            "$lookup": {
                "from": "player_statistics",
                "localField": "player_id",
                "foreignField": "player_id",
                "pipeline": [
                    {
                        "$match": {
                            "source_table": source_table,
                            "format": format_filter,
                            "super_over": False,
                        }
                    },
                    {"$project": {"_id": 0, "value": f"${metric_field}"}},
                    {"$limit": 1},
                ],
                "as": "ranking_stats",
            }
        },
        {
            "$addFields": {
                "ranking_value": {"$arrayElemAt": ["$ranking_stats.value", 0]},
                "ranking_present": {
                    "$cond": [
                        {
                            "$ne": [
                                {"$arrayElemAt": ["$ranking_stats.value", 0]},
                                None,
                            ]
                        },
                        1,
                        0,
                    ]
                },
            }
        },
        {
            "$sort": {
                "ranking_present": -1,
                "ranking_value": direction,
                "player_id": ASCENDING,
            }
        },
    ]


async def list_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    """Unranked directory, ordered deterministically by ``player_id``."""
    query = _search_query(search)
    collection = database["players"]
    cursor = (
        collection.find(query, PLAYER_PROJECTION)
        .sort("player_id", ASCENDING)
        .skip(offset)
        .limit(limit)
    )
    documents = [document async for document in cursor]
    total_items = await collection.count_documents(query)
    return documents, total_items


async def list_ranked_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    search: str | None,
    limit: int,
    offset: int,
    source_table: str,
    format_filter: str,
    metric_field: str,
    direction: int,
) -> tuple[list[dict[str, Any]], int]:
    """Rank players by a stored statistics metric *before* pagination.

    The pipeline sorts the whole (optionally search-filtered) player set by
    metric, then applies ``$skip``/``$limit``, so page N is a slice of the
    global ranking rather than a per-page sort. ``rank`` is computed from the
    pre-pagination position (``$setWindowFields`` with ``$documentNumber``),
    so ranks are stable across pages.
    """
    pipeline: list[dict[str, Any]] = [
        {"$match": _search_query(search)},
        *_ranking_stages(source_table, format_filter, metric_field, direction),
        {
            "$facet": {
                "total": [{"$count": "value"}],
                "page": [
                    {"$skip": offset},
                    {"$limit": limit},
                    {
                        "$project": {
                            "_id": 0,
                            "player_id": 1,
                            "source_names": 1,
                            **{field: 1 for field in PLAYER_PROFILE_FIELDS},
                            "ranking_value": 1,
                        }
                    },
                ],
            }
        },
    ]
    cursor = await database["players"].aggregate(pipeline)
    rows = [document async for document in cursor]
    if not rows:
        return [], 0
    result = rows[0]
    total_items = (
        int(result["total"][0]["value"]) if result.get("total") else 0
    )
    page_documents = list(result.get("page") or [])
    for position, document in enumerate(page_documents, start=offset + 1):
        document["rank"] = position
    return page_documents, total_items


async def get_player(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> dict[str, Any] | None:
    return await database["players"].find_one(
        {"player_id": player_id},
        PLAYER_PROJECTION,
    )


async def player_exists(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
) -> bool:
    document = await database["players"].find_one(
        {"player_id": player_id},
        {"_id": False, "player_id": True},
    )
    return document is not None
