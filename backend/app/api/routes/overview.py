from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.overview import OverviewResponse
from app.services.overview import (
    OverviewDataUnavailableError,
    get_overview,
)

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("", response_model=OverviewResponse)
async def overview(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
) -> OverviewResponse:
    try:
        return await get_overview(database)
    except OverviewDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Overview data unavailable",
        ) from error
