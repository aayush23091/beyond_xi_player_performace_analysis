from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.matches import (
    MatchFormat,
    MatchListResponse,
    MatchResponse,
    MatchSortField,
    MatchSortOrder,
)
from app.services.matches import (
    MatchDataUnavailableError,
    MatchNotFoundError,
    get_match,
    list_matches,
)

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=MatchListResponse)
async def match_directory(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        MatchFormat | None,
        Query(alias="format"),
    ] = None,
    team: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    venue_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort_by: MatchSortField = "start_date",
    sort_order: MatchSortOrder = "desc",
) -> MatchListResponse:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date",
        )
    try:
        return await list_matches(
            database,
            format_filter=format_filter,
            team=team,
            venue_id=venue_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )
    except MatchDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Match data unavailable",
        ) from error


@router.get(
    "/{format}/{match_id}",
    response_model=MatchResponse,
    responses={404: {"description": "Match not found"}},
)
async def match_detail(
    format: MatchFormat,
    match_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
) -> MatchResponse:
    try:
        return await get_match(
            database,
            format_filter=format,
            match_id=match_id,
        )
    except MatchNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Match not found",
        ) from error
    except MatchDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Match data unavailable",
        ) from error
