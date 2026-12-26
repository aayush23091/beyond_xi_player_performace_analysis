from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.player_comparison import PlayerComparisonResponse
from app.schemas.player_statistics import StatisticFormat
from app.services.player_comparison import (
    ComparisonValidationError,
    PlayerComparisonUnavailableError,
    UnknownPlayerError,
    compare_players,
)

router = APIRouter(prefix="/players", tags=["players"])


async def _comparison_response(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
    format_filter: StatisticFormat | None,
) -> PlayerComparisonResponse:
    try:
        return await compare_players(
            database,
            player_ids=player_ids,
            format_filter=format_filter or "all",
        )
    except UnknownPlayerError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": "One or more players not found",
                "missing_player_ids": error.missing_ids,
            },
        ) from error
    except ComparisonValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error.detail,
        ) from error
    except PlayerComparisonUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Player comparison data unavailable",
        ) from error


@router.get(
    "/compare",
    response_model=PlayerComparisonResponse,
    responses={
        404: {"description": "One or more players not found"},
        422: {"description": "Invalid query parameters"},
    },
)
async def compare_players_endpoint(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    player_ids: Annotated[
        list[str],
        Query(default_factory=list, min_length=2, max_length=5),
    ],
    format_filter: Annotated[
        StatisticFormat | None,
        Query(alias="format"),
    ] = "all",
) -> PlayerComparisonResponse:
    # Validate whitespace-only and duplicate IDs before querying the database.
    seen: set[str] = set()
    for player_id in player_ids:
        if not player_id or not player_id.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="player_ids must not be empty or whitespace-only",
            )
        if player_id in seen:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"duplicate player ID: {player_id}",
            )
        seen.add(player_id)

    return await _comparison_response(database, player_ids, format_filter)
