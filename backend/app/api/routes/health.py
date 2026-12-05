from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pymongo.asynchronous.database import AsyncDatabase
from starlette.responses import Response

from app.db.mongodb import get_database
from app.schemas.health import HealthResponse
from app.services.health import database_is_healthy

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/database",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def database_health(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
) -> Response | HealthResponse:
    if not await database_is_healthy(database):
        return JSONResponse(
            status_code=503,
            content=HealthResponse(status="unavailable").model_dump(),
        )
    return HealthResponse(status="ok")
