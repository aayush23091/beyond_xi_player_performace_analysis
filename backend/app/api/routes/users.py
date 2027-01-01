from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status, HTTPException
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps.auth import get_current_user, get_settings
from app.core.config import Settings
from app.db.mongodb import get_database
from app.schemas.auth import UpdateProfileRequest, UserResponse
from app.schemas.comparison import (
    SavedComparisonCreateRequest,
    SavedComparisonListResponse,
    SavedComparisonResponse,
)
from app.schemas.predictions import (
    PredictionHistoryFormat,
    PredictionHistoryResponse,
)
from app.services.auth import AuthService
from app.services.player_comparison import (
    ComparisonValidationError,
    PlayerComparisonUnavailableError,
    UnknownPlayerError,
)
from app.services.prediction_history import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    PredictionHistoryUnavailableError,
    get_prediction_history,
)
from app.services.saved_comparisons import (
    SavedComparisonUnavailableError,
    delete_comparison,
    list_comparisons,
    save_comparison,
)
from app.repositories.favorites import FavoriteRepository
from app.repositories.players import player_exists
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard import DashboardUnavailableError, get_dashboard

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])

def _to_user_response(user: dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(user.get("_id")),
        full_name=user.get("full_name", ""),
        email=user.get("email", ""),
        role=user.get("role", "user"),
        created_at=user.get("created_at"),
    )

@router.patch("/me", response_model=UserResponse)
async def update_me(
    payload: UpdateProfileRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> UserResponse:
    service = AuthService(database)
    user = await service.update_profile(str(current_user["_id"]), payload.full_name)
    return _to_user_response(user)


@router.get("/me/favorites")
async def list_favorites(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> list[dict[str, Any]]:
    repo = FavoriteRepository(database)
    docs = await repo.list_by_user(current_user["_id"])
    result = []
    for doc in docs:
        player = await database["players"].find_one(
            {"player_id": doc["player_id"]},
            {"_id": False, "player_id": True, "source_names": True, "photo_url": True},
        )
        result.append({
            "player_id": doc["player_id"],
            "created_at": doc["created_at"],
            "player": player,
        })
    return result

@router.post("/me/favorites/{player_id}", status_code=status.HTTP_201_CREATED)
async def add_favorite(
    player_id: str,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> dict[str, Any]:
    from pymongo.errors import DuplicateKeyError
    exists = await player_exists(database, player_id)
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    repo = FavoriteRepository(database)
    uid = current_user["_id"]
    try:
        doc = await repo.insert(uid, player_id)
    except DuplicateKeyError:
        existing = await repo.find_one(uid, player_id)
        return {"player_id": player_id, "created_at": existing["created_at"] if existing else None}
    return {"player_id": player_id, "created_at": doc["created_at"]}

@router.delete("/me/favorites/{player_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_favorite(
    player_id: str,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> None:
    repo = FavoriteRepository(database)
    deleted = await repo.delete(current_user["_id"], player_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Favorite not found")
    return None


# ---------------------------------------------------------------------------
# Personal dashboard
# ---------------------------------------------------------------------------


@router.get(
    "/me/dashboard",
    response_model=DashboardResponse,
    responses={
        401: {"description": "Not authenticated"},
        503: {"description": "Dashboard data unavailable"},
    },
)
async def get_my_dashboard(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> DashboardResponse:
    """Return the authenticated user's personal dashboard overview.

    Every personal metric and recent-activity list is scoped to the token's
    owner (``current_user['_id']``). No user identifier is accepted from the
    query string or request body, and platform-wide statistics are never mixed
    in -- those remain on the public ``/api/v1/overview`` endpoint.
    """
    try:
        return await get_dashboard(database, current_user=current_user)
    except DashboardUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dashboard data unavailable",
        ) from error


# ---------------------------------------------------------------------------
# Prediction history
# ---------------------------------------------------------------------------


@router.get(
    "/me/predictions",
    response_model=PredictionHistoryResponse,
    responses={
        401: {"description": "Not authenticated"},
        503: {"description": "Prediction history unavailable"},
    },
)
async def list_my_predictions(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    format: Annotated[PredictionHistoryFormat, Query()] = "all",
) -> PredictionHistoryResponse:
    """List the authenticated user's non-expired predictions, newest first.

    Ownership is derived exclusively from ``current_user['_id']``; anonymous
    predictions (stored with ``user_id: null``) and expired records are never
    returned, even if TTL cleanup has not run yet.
    """
    try:
        return await get_prediction_history(
            database,
            user_id=current_user["_id"],
            page=page,
            page_size=page_size,
            format_filter=None if format == "all" else format,
        )
    except PredictionHistoryUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prediction history unavailable",
        ) from error


# ---------------------------------------------------------------------------
# Saved comparisons
# ---------------------------------------------------------------------------


@router.post(
    "/me/comparisons",
    response_model=SavedComparisonResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"description": "One or more players not found"},
        422: {"description": "Invalid comparison request"},
    },
)
async def create_comparison(
    payload: SavedComparisonCreateRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> SavedComparisonResponse:
    """Save the authenticated user's comparison.

    Ownership comes only from ``current_user['_id']``; the request schema
    rejects unknown fields (including a client-supplied ``user_id``).
    """
    try:
        saved, _created = await save_comparison(
            database,
            user_id=current_user["_id"],
            player_ids=payload.player_ids,
            format_filter=payload.format,
            label=payload.label,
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
    except SavedComparisonUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved comparisons unavailable",
        ) from error
    return saved


@router.get(
    "/me/comparisons",
    response_model=SavedComparisonListResponse,
    responses={401: {"description": "Not authenticated"}},
)
async def get_comparisons(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> SavedComparisonListResponse:
    """List the authenticated user's saved comparisons, newest first."""
    try:
        items = await list_comparisons(database, user_id=current_user["_id"])
    except SavedComparisonUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved comparisons unavailable",
        ) from error
    return SavedComparisonListResponse(items=items, total=len(items))


@router.delete(
    "/me/comparisons/{comparison_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Saved comparison not found"}},
)
async def remove_comparison(
    comparison_id: str,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    database: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_database)],
) -> None:
    """Delete one saved comparison owned by the authenticated user."""
    try:
        deleted = await delete_comparison(
            database,
            user_id=current_user["_id"],
            comparison_id=comparison_id,
        )
    except SavedComparisonUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Saved comparisons unavailable",
        ) from error
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved comparison not found",
        )
    return None
