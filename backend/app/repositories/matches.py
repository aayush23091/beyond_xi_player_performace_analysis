from __future__ import annotations

from datetime import date
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.schemas.matches import MatchSortField, MatchSortOrder

MATCH_PROJECTION = {
    "_id": False,
    "format": True,
    "match_id": True,
    "match_type": True,
    "data_version": True,
    "revision": True,
    "source_filename": True,
    "created": True,
    "dates": True,
    "team_names": True,
    "gender": True,
    "venue": True,
    "venue_id": True,
    "city": True,
    "balls_per_over": True,
    "overs": True,
    "match_type_number": True,
    "innings_count": True,
    "missing_annotations_json": True,
}


def _match_sort(
    sort_by: MatchSortField,
    sort_order: MatchSortOrder,
) -> list[tuple[str, int]]:
    direction = ASCENDING if sort_order == "asc" else DESCENDING
    if sort_by == "start_date":
        return [
            ("dates.0", direction),
            ("format", ASCENDING),
            ("match_id", ASCENDING),
        ]
    return [("match_id", direction), ("format", ASCENDING)]


async def list_matches(
    database: AsyncDatabase[dict[str, Any]],
    *,
    format_filter: str | None,
    team: str | None,
    venue_id: str | None,
    start_date: date | None,
    end_date: date | None,
    limit: int,
    offset: int,
    sort_by: MatchSortField,
    sort_order: MatchSortOrder,
) -> tuple[list[dict[str, Any]], int]:
    query: dict[str, Any] = {}
    if format_filter is not None:
        query["format"] = format_filter
    if team is not None:
        query["team_names"] = team
    if venue_id is not None:
        query["venue_id"] = venue_id
    date_range: dict[str, str] = {}
    if start_date is not None:
        date_range["$gte"] = start_date.isoformat()
    if end_date is not None:
        date_range["$lte"] = end_date.isoformat()
    if date_range:
        query["dates.0"] = date_range

    collection = database["matches"]
    cursor = (
        collection.find(query, MATCH_PROJECTION)
        .sort(_match_sort(sort_by, sort_order))
        .skip(offset)
        .limit(limit)
    )
    documents = [document async for document in cursor]
    total_items = await collection.count_documents(query)
    return documents, total_items


async def get_match(
    database: AsyncDatabase[dict[str, Any]],
    *,
    format_filter: str,
    match_id: str,
) -> dict[str, Any] | None:
    return await database["matches"].find_one(
        {"format": format_filter, "match_id": match_id},
        MATCH_PROJECTION,
    )
