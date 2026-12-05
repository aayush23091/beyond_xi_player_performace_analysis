from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

MatchFormat = Literal["test", "odi", "t20i"]
MatchSortField = Literal["start_date", "match_id"]
MatchSortOrder = Literal["asc", "desc"]


class MatchResponse(BaseModel):
    format: MatchFormat
    match_id: str
    match_type: str | None
    data_version: str | None
    revision: int | None
    source_filename: str
    created: str | None
    dates: list[str] | None
    team_names: list[str]
    gender: str | None
    venue: str | None
    venue_id: str | None
    city: str | None
    balls_per_over: int | None
    overs: int | None
    match_type_number: int | None
    innings_count: int | None
    missing_annotations_json: str | None


class MatchListResponse(BaseModel):
    items: list[MatchResponse]
    total_items: int
    limit: int
    offset: int
