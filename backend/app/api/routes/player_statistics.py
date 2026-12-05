from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.player_statistics import (
    PlayerFormat,
    PlayerStatisticsResponse,
)
from app.services.player_statistics import (
    PlayerNotFoundError,
    PlayerStatisticsUnavailableError,
    StatisticsEndpoint,
    get_player_statistics,
)

router = APIRouter(
    prefix="/players/{player_id}/statistics",
    tags=["player statistics"],
)


async def _statistics_response(
    database: AsyncDatabase[dict[str, Any]],
    player_id: str,
    endpoint: StatisticsEndpoint,
    format_filter: PlayerFormat | None,
) -> PlayerStatisticsResponse:
    try:
        return await get_player_statistics(
            database,
            player_id=player_id,
            endpoint=endpoint,
            format_filter=format_filter,
        )
    except PlayerNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        ) from error
    except PlayerStatisticsUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Player statistics unavailable",
        ) from error


@router.get("", response_model=PlayerStatisticsResponse)
async def career_statistics(
    player_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        PlayerFormat | None,
        Query(alias="format"),
    ] = None,
) -> PlayerStatisticsResponse:
    return await _statistics_response(
        database,
        player_id,
        "career",
        format_filter,
    )


@router.get("/yearly", response_model=PlayerStatisticsResponse)
async def yearly_statistics(
    player_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        PlayerFormat | None,
        Query(alias="format"),
    ] = None,
) -> PlayerStatisticsResponse:
    return await _statistics_response(
        database,
        player_id,
        "yearly",
        format_filter,
    )


@router.get("/opposition", response_model=PlayerStatisticsResponse)
async def opposition_statistics(
    player_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        PlayerFormat | None,
        Query(alias="format"),
    ] = None,
) -> PlayerStatisticsResponse:
    return await _statistics_response(
        database,
        player_id,
        "opposition",
        format_filter,
    )


@router.get("/venue", response_model=PlayerStatisticsResponse)
async def venue_statistics(
    player_id: str,
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        PlayerFormat | None,
        Query(alias="format"),
    ] = None,
) -> PlayerStatisticsResponse:
    return await _statistics_response(
        database,
        player_id,
        "venue",
        format_filter,
    )
