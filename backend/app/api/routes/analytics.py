from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import get_database
from app.schemas.analytics import (
    AnalyticsFormat,
    DismissalAnalyticsResponse,
    HistoricalTrendsResponse,
)
from app.services.analytics_common import (
    AnalyticsDataUnavailableError,
    AnalyticsQueryError,
)
from app.services.analytics_dismissals import get_dismissal_analytics
from app.services.analytics_historical import get_historical_trends

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/historical", response_model=HistoricalTrendsResponse)
async def historical_trends(
    database: Annotated[
        AsyncDatabase[dict[str, Any]],
        Depends(get_database),
    ],
    format_filter: Annotated[
        AnalyticsFormat,
        Query(alias="format"),
    ] = "all",
    start_year: Annotated[int | None, Query()] = None,
    end_year: Annotated[int | None, Query()] = None,
) -> HistoricalTrendsResponse:
    """Year-by-year historical aggregates across all players.

    ``format=all`` is a genuine combined aggregate across Test, ODI and T20I
    (not an arithmetic average of the three). Ratios are computed from summed
    numerators and denominators. Super-over records are excluded. The default
    year range covers the actual dataset coverage. ``start_year > end_year``
    returns 422.
    """
    try:
        return await get_historical_trends(
            database,
            format_filter=format_filter,
            start_year=start_year,
            end_year=end_year,
        )
    except AnalyticsQueryError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error.detail,
        ) from error
    except AnalyticsDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Historical analytics data unavailable",
        ) from error


@router.get("/historical/dismissals", response_model=DismissalAnalyticsResponse)
async def historical_dismissals(
    format_filter: Annotated[
        AnalyticsFormat,
        Query(alias="format"),
    ] = "all",
    start_year: Annotated[int | None, Query()] = None,
    end_year: Annotated[int | None, Query()] = None,
) -> DismissalAnalyticsResponse:
    """Dismissal-kind distribution over the normalized wickets dataset.

    All 14 source dismissal kinds are preserved (not merged). ``share`` is
    ``count / total_dismissals``. Super-over dismissals are excluded; the
    source ``bowler_credited`` classification is exposed per item. The
    aggregation is cached in-process by catalog snapshot id and format.
    """
    try:
        return get_dismissal_analytics(
            format_filter=format_filter,
            start_year=start_year,
            end_year=end_year,
        )
    except AnalyticsQueryError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error.detail,
        ) from error
    except AnalyticsDataUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Historical analytics data unavailable",
        ) from error
