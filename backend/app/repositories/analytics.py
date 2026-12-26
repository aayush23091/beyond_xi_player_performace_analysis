from __future__ import annotations

from typing import Any

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

# The historical trends endpoint reads the pre-aggregated yearly player table
# instead of scanning deliveries per request. ``super_over = false`` keeps
# regulation records separate from super-over rows, which are stored under a
# dedicated ``super_over = true`` grain.
YEARLY_SOURCE_TABLE = "player_yearly_statistics"

# Sums used to derive aggregate ratios. Each value is summed across every
# player's yearly record for the group; ratios are then computed from these
# numerators/denominators, never by averaging per-player averages.
_YEARLY_GROUP = {
    "_id": "$year",
    "matches": {"$sum": "$matches"},
    "batting_runs": {"$sum": "$batting_runs"},
    "batting_outs": {"$sum": "$batting_outs"},
    "batting_balls_faced": {"$sum": "$batting_balls_faced"},
    "bowling_runs_conceded": {"$sum": "$bowling_runs_conceded"},
    "bowling_wickets": {"$sum": "$bowling_wickets"},
    "bowling_legal_balls": {"$sum": "$bowling_legal_balls"},
    # A sum is only complete when every contributing row is complete. ``$min``
    # of a boolean flags is false when at least one row is incomplete, which
    # turns the matching ratio into ``None`` rather than a partial guess.
    "batting_runs_complete": {"$min": "$batting_runs_complete"},
    "batting_balls_faced_complete": {"$min": "$batting_balls_faced_complete"},
    "bowling_runs_conceded_complete": {"$min": "$bowling_runs_conceded_complete"},
    "bowling_wickets_complete": {"$min": "$bowling_wickets_complete"},
    "bowling_legal_balls_complete": {"$min": "$bowling_legal_balls_complete"},
}


def _yearly_lookup_match(formats: list[str], year_query: dict[str, Any]) -> dict[str, Any]:
    match: dict[str, Any] = {
        "source_table": YEARLY_SOURCE_TABLE,
        "format": {"$in": formats},
        "super_over": False,
    }
    if "year" in year_query:
        match["year"] = year_query["year"]
    return match


async def year_coverage_bounds(
    database: AsyncDatabase[dict[str, Any]],
    formats: list[str],
) -> tuple[int | None, int | None]:
    """Return ``(min_year, max_year)`` present in the yearly table for formats."""
    match = {
        "source_table": YEARLY_SOURCE_TABLE,
        "format": {"$in": formats},
        "super_over": False,
        "year": {"$ne": None},
    }
    collected = await (
        await database["player_statistics"].aggregate(
            [
                {"$match": match},
                {"$group": {"_id": None, "min": {"$min": "$year"}, "max": {"$max": "$year"}}},
            ]
        )
    ).to_list(length=1)
    if not collected:
        return None, None
    row = collected[0]
    return row.get("min"), row.get("max")


async def aggregate_yearly_trends(
    database: AsyncDatabase[dict[str, Any]],
    *,
    formats: list[str],
    start_year: int | None,
    end_year: int | None,
) -> list[dict[str, Any]]:
    """Aggregate yearly player statistics into one row per year.

    Groups across all players and (for ``format=all``) across the three source
    formats in a single aggregation, so the combined view is a genuine
    combined aggregate rather than an average of per-format results.
    """
    year_range: dict[str, Any] = {}
    if start_year is not None:
        year_range["$gte"] = start_year
    if end_year is not None:
        year_range["$lte"] = end_year
    match = _yearly_lookup_match(formats, {"year": year_range} if year_range else {})

    pipeline: list[dict[str, Any]] = [
        {"$match": match},
        {"$group": _YEARLY_GROUP},
        {"$sort": {"_id": ASCENDING}},
    ]
    cursor = await database["player_statistics"].aggregate(pipeline)
    return [row async for row in cursor]
