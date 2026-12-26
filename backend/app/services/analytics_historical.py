"""Historical yearly trends analytics over the yearly player statistics table.

Source
------
The MongoDB ``player_statistics`` collection, filtered to
``source_table = "player_yearly_statistics"``, the requested format(s), and
``super_over = false``. Rows are pre-aggregated per player/format/year, so the
endpoint never scans the full deliveries dataset per request.

Metric correctness
------------------
Ratios are computed from summed numerators and denominators across all players
in a year, never by averaging individual player averages or strike rates:

* batting average = sum(batting_runs) / sum(batting_outs)
* batting strike rate = 100 * sum(batting_runs) / sum(batting_balls_faced)
* bowling average = sum(bowling_runs_conceded) / sum(bowling_wickets)
* bowling economy = 6 * sum(bowling_runs_conceded) / sum(bowling_legal_balls)
* bowling strike rate = sum(bowling_legal_balls) / sum(bowling_wickets)

A ratio is ``None`` when its denominator is zero or any contributing source row
is incomplete (its ``*_complete`` flag is false or the required value is
missing); missing values are never coerced to zero.

Match counting
--------------
``matches`` is the number of distinct matches in the year for the requested
format, taken from the authoritative ``matches`` collection (each match has a
unique ``(format, match_id)`` and match IDs are globally unique). Player-level
match counts are never summed, because the same match would be counted once
per participating player.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from pymongo.errors import PyMongoError
from pymongo.asynchronous.database import AsyncDatabase

from app.data.parquet_catalog import ParquetCatalog
from app.repositories.analytics import (
    aggregate_yearly_trends,
    year_coverage_bounds,
)
from app.schemas.analytics import (
    AnalyticsFormat,
    HistoricalFilters,
    HistoricalTrendPoint,
    HistoricalTrendsResponse,
)
from app.services.analytics_common import (
    AnalyticsDataUnavailableError,
    build_coverage,
    catalog_latest_match_date,
    resolve_catalog,
    resolve_formats,
    today_utc,
    validate_year_range,
)

# The authoritative match collection used for distinct-match counting.
MATCHES_COLLECTION = "matches"


def _ratio(numerator: float | None, denominator: float | None, scale: float = 1.0) -> float | None:
    """Return ``scale * numerator / denominator`` or ``None`` when undefined."""
    if numerator is None or denominator is None:
        return None
    if denominator == 0:
        return None
    return (scale * numerator) / denominator


def _complete_ratio(
    numerator: float | None,
    denominator: float | None,
    *,
    numerator_complete: Any,
    denominator_complete: Any,
    scale: float = 1.0,
) -> float | None:
    """Return a ratio only when both source totals are complete and defined."""
    if numerator_complete is False or denominator_complete is False:
        return None
    return _ratio(numerator, denominator, scale)


def _first_date_year(dates: Any) -> int | None:
    if dates is None:
        return None
    try:
        first = list(dates)[0]
    except (TypeError, IndexError):
        return None
    if first is None:
        return None
    try:
        year = int(str(first)[:4])
    except (TypeError, ValueError):
        return None
    return year if 1000 <= year <= 9999 else None


async def _distinct_matches_by_year(
    database: AsyncDatabase[dict[str, Any]],
    formats: list[str],
    start_year: int | None,
    end_year: int | None,
) -> dict[int, int]:
    """Count distinct matches per first-date year for the given formats.

    The match year is the first element of the stored ``dates`` list, matching
    the derived-statistics yearly grain. Reads the authoritative ``matches``
    collection (each match has a unique ``(format, match_id)``) and collects
    distinct match IDs per year, so a match is never counted once per player.
    """
    cursor = database[MATCHES_COLLECTION].find(
        {"format": {"$in": formats}},
        {"_id": False, "match_id": True, "format": True, "dates": True},
    )
    match_ids_by_year: dict[int, set[str]] = {}
    async for document in cursor:
        year = _first_date_year(document.get("dates"))
        if year is None:
            continue
        if start_year is not None and year < start_year:
            continue
        if end_year is not None and year > end_year:
            continue
        match_id = document.get("match_id")
        if match_id is None:
            continue
        match_ids_by_year.setdefault(year, set()).add(str(match_id))
    return {year: len(ids) for year, ids in match_ids_by_year.items()}


def _build_point(
    *,
    year: int,
    format_label: str,
    row: dict[str, Any],
    matches: int,
    partial: bool,
) -> HistoricalTrendPoint:
    runs = row.get("batting_runs")
    outs = row.get("batting_outs")
    balls_faced = row.get("batting_balls_faced")
    runs_conceded = row.get("bowling_runs_conceded")
    wickets = row.get("bowling_wickets")
    legal_balls = row.get("bowling_legal_balls")

    batting_average = _complete_ratio(
        runs,
        outs,
        numerator_complete=row.get("batting_runs_complete"),
        denominator_complete=True,
    )
    batting_strike_rate = _complete_ratio(
        runs,
        balls_faced,
        numerator_complete=row.get("batting_runs_complete"),
        denominator_complete=row.get("batting_balls_faced_complete"),
        scale=100.0,
    )
    bowling_average = _complete_ratio(
        runs_conceded,
        wickets,
        numerator_complete=row.get("bowling_runs_conceded_complete"),
        denominator_complete=row.get("bowling_wickets_complete"),
    )
    bowling_economy = _complete_ratio(
        runs_conceded,
        legal_balls,
        numerator_complete=row.get("bowling_runs_conceded_complete"),
        denominator_complete=row.get("bowling_legal_balls_complete"),
        scale=6.0,
    )
    bowling_strike_rate = _complete_ratio(
        legal_balls,
        wickets,
        numerator_complete=row.get("bowling_legal_balls_complete"),
        denominator_complete=row.get("bowling_wickets_complete"),
    )

    return HistoricalTrendPoint(
        year=year,
        format=format_label,
        matches=matches,
        runs=runs,
        wickets=wickets,
        batting_average=batting_average,
        batting_strike_rate=batting_strike_rate,
        bowling_average=bowling_average,
        bowling_economy_rate=bowling_economy,
        bowling_strike_rate=bowling_strike_rate,
        partial=partial,
    )


async def get_historical_trends(
    database: AsyncDatabase[dict[str, Any]],
    *,
    format_filter: AnalyticsFormat,
    start_year: int | None,
    end_year: int | None,
    catalog: ParquetCatalog | None = None,
    today: date | None = None,
) -> HistoricalTrendsResponse:
    """Aggregate yearly historical trends from the yearly statistics table."""
    validate_year_range(start_year, end_year)
    formats = resolve_formats(format_filter)

    try:
        coverage_start, coverage_end = await year_coverage_bounds(database, formats)
    except PyMongoError as error:
        raise AnalyticsDataUnavailableError("Historical statistics unavailable") from error

    # Reversed ranges were rejected above. A range entirely outside the
    # dataset coverage simply yields an empty series with the actual coverage
    # still reported in the response.
    try:
        rows = await aggregate_yearly_trends(
            database,
            formats=formats,
            start_year=start_year,
            end_year=end_year,
        )
    except PyMongoError as error:
        raise AnalyticsDataUnavailableError("Historical statistics unavailable") from error

    effective_years = [int(row["_id"]) for row in rows if row.get("_id") is not None]
    effective_start = min(effective_years) if effective_years else None
    effective_end = max(effective_years) if effective_years else None

    try:
        match_year_counts = await _distinct_matches_by_year(
            database, formats, effective_start, effective_end
        )
    except PyMongoError as error:
        raise AnalyticsDataUnavailableError("Historical statistics unavailable") from error

    # Resolve the as-of date from the catalog when available; the catalog is
    # optional metadata, so a missing/uninitialized catalog degrades to today.
    as_of: date
    try:
        resolved_catalog = resolve_catalog(catalog)
        as_of = catalog_latest_match_date(resolved_catalog) or (today or today_utc())
    except AnalyticsDataUnavailableError:
        as_of = today or today_utc()

    coverage_partial = (
        coverage_end is not None and as_of.year <= coverage_end
    )
    partial_years: set[int] = set()
    if coverage_partial and coverage_end is not None:
        partial_years.add(coverage_end)

    points: list[HistoricalTrendPoint] = []
    for row in rows:
        year = row.get("_id")
        if year is None:
            continue
        year_int = int(year)
        points.append(
            _build_point(
                year=year_int,
                format_label=format_filter,
                row=row,
                matches=match_year_counts.get(year_int, 0),
                partial=year_int in partial_years,
            )
        )

    coverage = build_coverage(
        coverage_start_year=coverage_start,
        coverage_end_year=coverage_end,
        first_year=effective_start,
        last_year=effective_end,
        as_of=as_of,
        partial_years=sorted(partial_years),
    )

    return HistoricalTrendsResponse(
        filters=HistoricalFilters(
            format=format_filter,
            start_year=start_year,
            end_year=end_year,
        ),
        coverage=coverage,
        points=points,
    )
