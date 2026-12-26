from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

# ``all`` is a genuine combined aggregate across the three source formats; it
# is not a source format stored in the Parquet tables.
AnalyticsFormat = Literal["all", "test", "odi", "t20i"]


class HistoricalFilters(BaseModel):
    """Resolved request filters.

    ``start_year``/``end_year`` echo the caller's inclusive range (``None``
    when not supplied); the effective filtered years are reported as
    ``coverage.first_year``/``coverage.last_year``.
    """

    format: AnalyticsFormat
    start_year: int | None
    end_year: int | None


class HistoricalCoverage(BaseModel):
    """Actual dataset coverage for the requested format.

    ``coverage_start_year``/``coverage_end_year`` are the first and last years
    that exist in the source data for the requested format; they are not the
    illustrative UI periods. ``first_year``/``last_year`` are the bounds of the
    returned points (``None`` when the series is empty).

    ``coverage_end_partial`` is true when the latest covered year has not yet
    completed (``as_of`` falls inside that year), so the latest point is a
    partial year. ``as_of`` is the latest source match date in the catalog, or
    the current UTC date when no catalog snapshot is available.
    """

    coverage_start_year: int | None
    coverage_end_year: int | None
    first_year: int | None
    last_year: int | None
    as_of: str
    coverage_end_partial: bool
    partial_years: list[int]


class HistoricalTrendPoint(BaseModel):
    """One aggregated year of historical player statistics.

    Integer totals are the cross-player sum of the stored yearly statistics
    records. Ratios are calculated from summed numerators and denominators
    (not by averaging individual players) and stay ``None`` when the
    denominator is zero or a required source value is incomplete.
    """

    year: int
    format: str
    matches: int
    runs: int | None
    wickets: int | None
    batting_average: float | None
    batting_strike_rate: float | None
    bowling_average: float | None
    bowling_economy_rate: float | None
    bowling_strike_rate: float | None
    partial: bool


class HistoricalTrendsResponse(BaseModel):
    filters: HistoricalFilters
    coverage: HistoricalCoverage
    points: list[HistoricalTrendPoint]


class DismissalItem(BaseModel):
    kind: str
    count: int
    share: float | None
    bowler_credited: bool | None


class DismissalAnalyticsResponse(BaseModel):
    filters: HistoricalFilters
    items: list[DismissalItem]
    total_dismissals: int
    coverage: HistoricalCoverage
