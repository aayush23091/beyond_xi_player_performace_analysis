from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

# Career statistics are the authoritative source for aggregate player metrics.
# The ``all`` format record already rolls up every format, so it is the only
# record used for career totals -- this avoids double counting across formats.
# Super-over records are separate supplementary records and are excluded.
CAREER_SOURCE_TABLE = "player_career_statistics"
CAREER_FORMAT_ALL = "all"

MATCH_FORMATS: tuple[str, ...] = ("test", "odi", "t20i")

RECENT_MATCH_PROJECTION = {
    "_id": False,
    "format": True,
    "match_id": True,
    "dates": True,
    "team_names": True,
    "venue": True,
}

PLAYER_NAME_PROJECTION = {
    "_id": False,
    "player_id": True,
    "source_names": True,
}


async def count_players(
    database: AsyncDatabase[dict[str, Any]],
) -> int:
    return await database["players"].count_documents({})


async def count_matches(
    database: AsyncDatabase[dict[str, Any]],
) -> int:
    return await database["matches"].count_documents({})


async def count_matches_by_format(
    database: AsyncDatabase[dict[str, Any]],
) -> dict[str, int]:
    """Count matches per format using one authoritative source (MongoDB)."""
    return {
        fmt: await database["matches"].count_documents({"format": fmt})
        for fmt in MATCH_FORMATS
    }


async def aggregate_career_totals(
    database: AsyncDatabase[dict[str, Any]],
) -> dict[str, int | None]:
    """Sum career batting runs and bowling wickets across all players.

    Only ``format == "all"`` and ``super_over == False`` career records are
    considered, so each player contributes at most one record and there is no
    double counting across formats or super-overs. Null statistics are ignored
    by ``$sum``; when no qualifying record exists the totals are reported as
    ``None`` rather than ``0``.
    """
    pipeline = [
        {
            "$match": {
                "source_table": CAREER_SOURCE_TABLE,
                "format": CAREER_FORMAT_ALL,
                "super_over": False,
            }
        },
        {
            "$group": {
                "_id": None,
                "total_runs": {"$sum": "$batting_runs"},
                "total_wickets": {"$sum": "$bowling_wickets"},
                "records": {"$sum": 1},
            }
        },
    ]
    cursor = await database["player_statistics"].aggregate(pipeline)
    rows = await cursor.to_list(length=1)
    if not rows:
        return {"total_runs": None, "total_wickets": None}
    row = rows[0]
    if int(row.get("records", 0) or 0) == 0:
        return {"total_runs": None, "total_wickets": None}
    return {
        "total_runs": row.get("total_runs"),
        "total_wickets": row.get("total_wickets"),
    }


async def top_career_batting(
    database: AsyncDatabase[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Top career run scorers.

    Groups ``format == "all"`` / ``super_over == False`` career records by
    player, sums batting runs, and sorts by runs descending with player_id
    ascending as a deterministic tie-break. Players with null runs are excluded.
    """
    pipeline = [
        {
            "$match": {
                "source_table": CAREER_SOURCE_TABLE,
                "format": CAREER_FORMAT_ALL,
                "super_over": False,
                "batting_runs": {"$ne": None},
            }
        },
        {"$group": {"_id": "$player_id", "runs": {"$sum": "$batting_runs"}}},
        {"$sort": {"runs": DESCENDING, "_id": ASCENDING}},
        {"$limit": limit},
    ]
    cursor = await database["player_statistics"].aggregate(pipeline)
    rows = await cursor.to_list(length=None)
    return [
        {"player_id": row["_id"], "runs": int(row["runs"])} for row in rows
    ]


async def top_career_bowling(
    database: AsyncDatabase[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Top career wicket takers.

    Mirrors :func:`top_career_batting` using bowling wickets.
    """
    pipeline = [
        {
            "$match": {
                "source_table": CAREER_SOURCE_TABLE,
                "format": CAREER_FORMAT_ALL,
                "super_over": False,
                "bowling_wickets": {"$ne": None},
            }
        },
        {"$group": {"_id": "$player_id", "wickets": {"$sum": "$bowling_wickets"}}},
        {"$sort": {"wickets": DESCENDING, "_id": ASCENDING}},
        {"$limit": limit},
    ]
    cursor = await database["player_statistics"].aggregate(pipeline)
    rows = await cursor.to_list(length=None)
    return [
        {"player_id": row["_id"], "wickets": int(row["wickets"])} for row in rows
    ]


async def list_recent_matches(
    database: AsyncDatabase[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Most recent matches by stored start date, newest first."""
    cursor = (
        database["matches"]
        .find({}, RECENT_MATCH_PROJECTION)
        .sort([("dates.0", DESCENDING), ("match_id", ASCENDING)])
        .limit(limit)
    )
    return [document async for document in cursor]


async def distinct_match_count(
    database: AsyncDatabase[dict[str, Any]],
) -> int:
    ids = await database["matches"].distinct("match_id")
    return len(ids)


async def player_names_by_ids(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
) -> dict[str, str | None]:
    """Resolve display names using the players source-name convention."""
    if not player_ids:
        return {}
    cursor = database["players"].find(
        {"player_id": {"$in": player_ids}}, PLAYER_NAME_PROJECTION
    )
    names: dict[str, str | None] = {}
    async for document in cursor:
        source_names = document.get("source_names") or []
        names[document["player_id"]] = (
            source_names[0] if source_names else None
        )
    return names
