from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.player_comparison import (
    CAREER_FORMAT_ALL,
    CAREER_SOURCE_TABLE,
    FORMAT_SOURCE_TABLE,
    get_players_by_ids,
    list_player_statistics_batch,
)
from app.schemas.player_comparison import (
    ComparisonBatting,
    ComparisonBowling,
    ComparisonCompleteness,
    ComparisonFielding,
    PlayerComparisonEntry,
    PlayerComparisonResponse,
)
from app.schemas.player_statistics import StatisticFormat

logger = logging.getLogger(__name__)

MIN_COMPARISON_PLAYERS = 2
MAX_COMPARISON_PLAYERS = 5
VALID_FORMATS: tuple[str, ...] = ("all", "test", "odi", "t20i")


class ComparisonValidationError(Exception):
    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class UnknownPlayerError(Exception):
    def __init__(self, missing_ids: list[str]) -> None:
        self.missing_ids = missing_ids
        super().__init__(
            f"Unknown player IDs: {', '.join(missing_ids)}"
        )


class PlayerComparisonUnavailableError(Exception):
    pass


def _validate_player_ids(player_ids: list[str]) -> None:
    if len(player_ids) < MIN_COMPARISON_PLAYERS:
        raise ComparisonValidationError(
            f"at least {MIN_COMPARISON_PLAYERS} player_ids are required"
        )
    if len(player_ids) > MAX_COMPARISON_PLAYERS:
        raise ComparisonValidationError(
            f"at most {MAX_COMPARISON_PLAYERS} player_ids are allowed"
        )
    seen: set[str] = set()
    for player_id in player_ids:
        if not player_id or not player_id.strip():
            raise ComparisonValidationError("player_ids must not be empty or whitespace-only")
        if player_id in seen:
            raise ComparisonValidationError(f"duplicate player ID: {player_id}")
        seen.add(player_id)


def _validate_format(format_filter: str) -> None:
    if format_filter not in VALID_FORMATS:
        raise ComparisonValidationError(
            f"invalid format: {format_filter}"
        )


def _batting_from_record(record: dict[str, Any] | None) -> ComparisonBatting:
    if record is None:
        return ComparisonBatting()
    return ComparisonBatting(
        matches=record.get("matches"),
        innings=record.get("batting_innings"),
        runs=record.get("batting_runs"),
        outs=record.get("batting_outs"),
        average=record.get("batting_average"),
        balls_faced=record.get("batting_balls_faced"),
        strike_rate=record.get("batting_strike_rate"),
        highest_score=record.get("batting_highest_score"),
        hundreds=record.get("batting_hundreds"),
        fifties=record.get("batting_fifties"),
        fours=record.get("batting_fours"),
        sixes=record.get("batting_sixes"),
    )


def _bowling_from_record(record: dict[str, Any] | None) -> ComparisonBowling:
    if record is None:
        return ComparisonBowling()
    return ComparisonBowling(
        matches=record.get("matches"),
        innings=record.get("bowling_innings"),
        balls_bowled=record.get("bowling_legal_balls"),
        runs_conceded=record.get("bowling_runs_conceded"),
        wickets=record.get("bowling_wickets"),
        average=record.get("bowling_average"),
        economy=record.get("bowling_economy_rate"),
        strike_rate=record.get("bowling_strike_rate"),
    )


def _fielding_from_record(record: dict[str, Any] | None) -> ComparisonFielding:
    if record is None:
        return ComparisonFielding()
    return ComparisonFielding(
        catches=record.get("fielding_catches"),
        run_outs=record.get("fielding_run_outs"),
        stumpings=record.get("fielding_stumpings"),
    )


def _completeness_from_record(
    record: dict[str, Any] | None,
) -> ComparisonCompleteness:
    if record is None:
        return ComparisonCompleteness()
    return ComparisonCompleteness(
        batting_runs_complete=record.get("batting_runs_complete"),
        batting_balls_faced_complete=record.get("batting_balls_faced_complete"),
        batting_boundaries_complete=record.get("batting_boundaries_complete"),
        bowling_legal_balls_complete=record.get("bowling_legal_balls_complete"),
        bowling_runs_conceded_complete=record.get("bowling_runs_conceded_complete"),
        bowling_wickets_complete=record.get("bowling_wickets_complete"),
    )


def _resolve_sources(
    format_filter: StatisticFormat | str,
) -> tuple[str, str | None]:
    """Return the source table and format filter for the requested format.

    Career (``all``) uses the authoritative career aggregate table; format
    comparisons use the per-format statistics table. Super-over records are
    excluded by the repository.
    """
    if format_filter == "all":
        return CAREER_SOURCE_TABLE, CAREER_FORMAT_ALL
    return FORMAT_SOURCE_TABLE, format_filter


async def compare_players(
    database: AsyncDatabase[dict[str, Any]],
    player_ids: list[str],
    format_filter: StatisticFormat | str = "all",
) -> PlayerComparisonResponse:
    _validate_player_ids(player_ids)
    _validate_format(format_filter)

    try:
        player_documents = await get_players_by_ids(database, player_ids)
    except PyMongoError as error:
        logger.warning("Player comparison identity query failed (%s)", type(error).__name__)
        raise PlayerComparisonUnavailableError from error

    found_ids = {document["player_id"] for document in player_documents}
    missing_ids = [pid for pid in player_ids if pid not in found_ids]
    if missing_ids:
        raise UnknownPlayerError(missing_ids)

    name_map: dict[str, str | None] = {}
    for document in player_documents:
        source_names = document.get("source_names") or []
        name_map[document["player_id"]] = source_names[0] if source_names else None

    source_table, source_format = _resolve_sources(format_filter)
    try:
        statistic_documents = await list_player_statistics_batch(
            database,
            player_ids,
            source_table,
            source_format,
        )
    except PyMongoError as error:
        logger.warning(
            "Player comparison statistics query failed (%s)",
            type(error).__name__,
        )
        raise PlayerComparisonUnavailableError from error

    statistics_map: dict[str, dict[str, Any]] = {}
    for document in statistic_documents:
        statistics_map[document["player_id"]] = document

    entries: list[PlayerComparisonEntry] = []
    for player_id in player_ids:
        record = statistics_map.get(player_id)
        entries.append(
            PlayerComparisonEntry(
                player_id=player_id,
                name=name_map.get(player_id),
                batting=_batting_from_record(record),
                bowling=_bowling_from_record(record),
                fielding=_fielding_from_record(record),
                completeness=_completeness_from_record(record),
            )
        )

    return PlayerComparisonResponse(
        format=format_filter,
        players=entries,
    )
