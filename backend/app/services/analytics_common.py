"""Shared request validation for the historical analytics endpoints."""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.data.parquet_catalog import (
    FORMATS,
    ParquetCatalog,
    ParquetCacheError,
    get_parquet_catalog,
)
from app.schemas.analytics import AnalyticsFormat, HistoricalCoverage


class AnalyticsQueryError(Exception):
    """Invalid query parameters (mapped to HTTP 422)."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class AnalyticsDataUnavailableError(Exception):
    """A required dependency (MongoDB or the Parquet catalog) is unavailable."""


# The three normalized source formats, in a stable UI order.
SOURCE_FORMATS: tuple[str, ...] = tuple(FORMATS)


def resolve_formats(format_filter: AnalyticsFormat) -> list[str]:
    """Return the source formats selected by the public format filter."""
    if format_filter == "all":
        return list(SOURCE_FORMATS)
    return [format_filter]


def validate_year_range(start_year: int | None, end_year: int | None) -> None:
    """Validate cumulative year filters.

    A reversed range is always a 422. Years must be plausible four-digit
    calendar years; out-of-coverage years are not rejected here because the
    data-dependent coverage check happens in the service once real bounds are
    known.
    """
    if start_year is not None and not 1000 <= start_year <= 9999:
        raise AnalyticsQueryError("start_year must be a four-digit year")
    if end_year is not None and not 1000 <= end_year <= 9999:
        raise AnalyticsQueryError("end_year must be a four-digit year")
    if start_year is not None and end_year is not None and start_year > end_year:
        raise AnalyticsQueryError("start_year must be on or before end_year")


def resolve_catalog(catalog: ParquetCatalog | None) -> ParquetCatalog:
    """Return the initialized process catalog, raising if it is unavailable."""
    if catalog is not None:
        try:
            loaded = catalog.is_loaded()
        except Exception as error:
            raise AnalyticsDataUnavailableError(
                "Parquet catalog is not loaded"
            ) from error
        if not loaded:
            raise AnalyticsDataUnavailableError("Parquet catalog is not loaded")
        return catalog
    try:
        resolved = get_parquet_catalog()
    except ParquetCacheError as error:
        raise AnalyticsDataUnavailableError(str(error)) from error
    try:
        loaded = resolved.is_loaded()
    except Exception as error:
        raise AnalyticsDataUnavailableError(
            "Parquet catalog is not loaded"
        ) from error
    if not loaded:
        raise AnalyticsDataUnavailableError("Parquet catalog is not loaded")
    return resolved


def catalog_latest_match_date(catalog: ParquetCatalog) -> date | None:
    """Latest source match end date in the catalog (None when unavailable)."""
    try:
        return catalog.latest_match_end_date()
    except Exception:
        return None


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def build_coverage(
    *,
    coverage_start_year: int | None,
    coverage_end_year: int | None,
    first_year: int | None,
    last_year: int | None,
    as_of: date,
    partial_years: list[int] | None = None,
) -> HistoricalCoverage:
    """Assemble the coverage block.

    ``coverage_end_partial`` is true when the latest covered year has not yet
    completed: ``as_of`` falls inside that year or earlier. A year is flagged
    as partial on the returned points only when ``as_of`` falls inside (or
    before) that year, so a fully elapsed year is never labelled partial.
    """
    coverage_end_partial = (
        coverage_end_year is not None and as_of.year <= coverage_end_year
    )
    effective_partial = {
        year for year in (partial_years or []) if as_of.year <= year
    }
    if coverage_end_partial and coverage_end_year is not None:
        effective_partial.add(coverage_end_year)
    return HistoricalCoverage(
        coverage_start_year=coverage_start_year,
        coverage_end_year=coverage_end_year,
        first_year=first_year,
        last_year=last_year,
        as_of=as_of.isoformat(),
        coverage_end_partial=coverage_end_partial,
        partial_years=sorted(effective_partial),
    )
