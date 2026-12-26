from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError

from app.data.parquet_catalog import ParquetCacheError, get_parquet_catalog
from app.repositories import overview as overview_repository
from app.schemas.overview import (
    DatasetCoverage,
    FormatDistributionEntry,
    MongoDBCoverage,
    OverviewResponse,
    ParquetCoverage,
    RecentMatch,
    SummaryMetrics,
    TopScorer,
    TopWicketTaker,
)

logger = logging.getLogger(__name__)

DEFAULT_RECENT_MATCH_LIMIT = 5
DEFAULT_TOP_PERFORMER_LIMIT = 5


class OverviewDataUnavailableError(Exception):
    pass


def _parquet_format_counts(frame: Any) -> dict[str, int]:
    counts = {fmt: 0 for fmt in overview_repository.MATCH_FORMATS}
    if frame is None or len(frame) == 0:
        return counts
    for value in frame["format"].dropna():
        if value in counts:
            counts[value] += 1
    return counts


def _parquet_date_range(frame: Any) -> dict[str, str | None]:
    earliest: str | None = None
    latest: str | None = None
    if frame is not None and len(frame) > 0:
        for dates in frame["dates"]:
            if not isinstance(dates, (list, tuple)) or len(dates) == 0:
                continue
            start = str(dates[0])
            end = str(dates[-1])
            if earliest is None or start < earliest:
                earliest = start
            if latest is None or end > latest:
                latest = end
    return {"earliest": earliest, "latest": latest}


async def _parquet_coverage(catalog: Any) -> ParquetCoverage | None:
    if catalog is None:
        return None
    try:
        metadata = catalog.snapshot_metadata()
    except Exception as error:  # degrade gracefully; catalog is optional metadata
        logger.warning(
            "Parquet snapshot metadata unavailable (%s)", type(error).__name__
        )
        return None

    row_counts = metadata.row_counts or {}
    matches_rows = row_counts.get("matches")

    matches_frame = None
    try:
        matches_frame = catalog.get_matches()
    except Exception as error:  # degrade gracefully
        logger.warning(
            "Parquet matches frame unavailable (%s)", type(error).__name__
        )

    date_range = _parquet_date_range(matches_frame)
    try:
        latest_end = catalog.latest_match_end_date()
    except Exception:
        latest_end = None
    if latest_end is not None:
        date_range["latest"] = latest_end.isoformat()

    return ParquetCoverage(
        snapshot_id=metadata.snapshot_id,
        matches_rows=matches_rows,
        players_rows=None,
        format_counts=_parquet_format_counts(matches_frame),
        date_range=date_range,
        formats_available=list(overview_repository.MATCH_FORMATS),
    )


async def get_overview(
    database: Any,
    *,
    recent_match_limit: int = DEFAULT_RECENT_MATCH_LIMIT,
    top_performer_limit: int = DEFAULT_TOP_PERFORMER_LIMIT,
    catalog: Any = None,
) -> OverviewResponse:
    if catalog is None:
        try:
            catalog = get_parquet_catalog()
        except ParquetCacheError:
            catalog = None

    try:
        total_players = await overview_repository.count_players(database)
        total_matches = await overview_repository.count_matches(database)
        format_counts = await overview_repository.count_matches_by_format(database)
        totals = await overview_repository.aggregate_career_totals(database)
        top_batting = await overview_repository.top_career_batting(
            database, top_performer_limit
        )
        top_bowling = await overview_repository.top_career_bowling(
            database, top_performer_limit
        )
        recent_match_documents = await overview_repository.list_recent_matches(
            database, recent_match_limit
        )
        unique_match_count = await overview_repository.distinct_match_count(database)
    except PyMongoError as error:
        logger.warning("Overview query failed (%s)", type(error).__name__)
        raise OverviewDataUnavailableError from error

    performer_ids = list(
        dict.fromkeys(
            [item["player_id"] for item in top_batting]
            + [item["player_id"] for item in top_bowling]
        )
    )
    name_map = await overview_repository.player_names_by_ids(
        database, performer_ids
    )

    top_scorers = [
        TopScorer(
            player_id=item["player_id"],
            name=name_map.get(item["player_id"]),
            runs=item["runs"],
        )
        for item in top_batting
    ]
    top_wicket_takers = [
        TopWicketTaker(
            player_id=item["player_id"],
            name=name_map.get(item["player_id"]),
            wickets=item["wickets"],
        )
        for item in top_bowling
    ]

    recent_matches = [
        RecentMatch(
            format=document["format"],
            match_id=document["match_id"],
            dates=document.get("dates"),
            team_names=document.get("team_names") or [],
            venue=document.get("venue"),
        )
        for document in recent_match_documents
    ]

    parquet_coverage = await _parquet_coverage(catalog)

    return OverviewResponse(
        summary=SummaryMetrics(
            total_players=total_players,
            total_matches=total_matches,
            total_runs=totals["total_runs"],
            total_wickets=totals["total_wickets"],
        ),
        format_distribution=[
            FormatDistributionEntry(format=fmt, matches=format_counts.get(fmt, 0))
            for fmt in overview_repository.MATCH_FORMATS
        ],
        top_scorers=top_scorers,
        top_wicket_takers=top_wicket_takers,
        recent_matches=recent_matches,
        dataset_coverage=DatasetCoverage(
            mongodb=MongoDBCoverage(
                matches=total_matches,
                players=total_players,
            ),
            parquet=parquet_coverage,
            unique_match_count=unique_match_count,
        ),
    )
