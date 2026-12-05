from __future__ import annotations

import logging
from datetime import date
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.repositories.matches import (
    get_match as get_match_document,
    list_matches as list_match_documents,
)
from app.schemas.matches import (
    MatchFormat,
    MatchListResponse,
    MatchResponse,
    MatchSortField,
    MatchSortOrder,
)

logger = logging.getLogger(__name__)


class MatchNotFoundError(Exception):
    pass


class MatchDataUnavailableError(Exception):
    pass


async def list_matches(
    database: AsyncDatabase[dict[str, Any]],
    *,
    format_filter: MatchFormat | None,
    team: str | None,
    venue_id: str | None,
    start_date: date | None,
    end_date: date | None,
    limit: int,
    offset: int,
    sort_by: MatchSortField,
    sort_order: MatchSortOrder,
) -> MatchListResponse:
    try:
        documents, total_items = await list_match_documents(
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
    except PyMongoError as error:
        logger.warning("Match listing query failed (%s)", type(error).__name__)
        raise MatchDataUnavailableError from error

    return MatchListResponse(
        items=[MatchResponse.model_validate(document) for document in documents],
        total_items=total_items,
        limit=limit,
        offset=offset,
    )


async def get_match(
    database: AsyncDatabase[dict[str, Any]],
    *,
    format_filter: MatchFormat,
    match_id: str,
) -> MatchResponse:
    try:
        document = await get_match_document(
            database,
            format_filter=format_filter,
            match_id=match_id,
        )
    except PyMongoError as error:
        logger.warning("Match detail query failed (%s)", type(error).__name__)
        raise MatchDataUnavailableError from error

    if document is None:
        raise MatchNotFoundError
    return MatchResponse.model_validate(document)
