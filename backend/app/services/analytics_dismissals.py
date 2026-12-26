"""Dismissal-kind distribution analytics over the normalized wickets dataset.

Source
------
The normalized Cricsheet ``wickets`` Parquet dataset (loaded by the process
Parquet catalog), joined to its parent ``innings`` row on
``(match_id, format, innings_order)`` and to its match metadata on
``(match_id, format)`` to obtain the match year (the first element of the
match's ``dates`` list, matching the derived-statistics yearly grain).

Every dismissal event is grouped by its source ``kind``. All 14 source kinds are
preserved and never merged; kinds not present in the filtered slice are still
returned with a count of zero so the response shape is stable. Bowler-credited
dismissals (``bowler_credited = true`` in the source: bowled, caught, caught and
bowled, lbw, stumped, hit wicket) are distinguished from non-bowler-credited
dismissals by a ``bowler_credited`` flag on each item.

Super-over handling
-------------------
Wickets whose parent innings is a super-over inning (``super_over = true``) are
excluded from the distribution so it reflects regulation dismissals only,
matching the super-over exclusion on the historical trends endpoint and the
players leaderboard. This decision is documented in ``docs/api_contract.md``.

Caching
-------
The per-(snapshot_id, format) year-by-kind count matrix is cached in-process.
The key includes the catalog snapshot id, so a changed dataset snapshot never
reuses stale rows. Year filters are applied to the cached matrix in memory, so
repeated requests for different years do not rescan the wickets dataset.
"""

from __future__ import annotations

from datetime import date
from threading import RLock
from typing import Any

from app.data.parquet_catalog import ParquetCatalog
from app.schemas.analytics import (
    AnalyticsFormat,
    DismissalAnalyticsResponse,
    DismissalItem,
    HistoricalFilters,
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

# The 14 dismissal kinds present in the normalized wickets dataset, in the
# canonical order used for the response. Any unexpected extra kind in a future
# snapshot is appended rather than dropped.
SOURCE_DISMISSAL_KINDS: tuple[str, ...] = (
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket",
    "run out",
    "retired hurt",
    "retired out",
    "retired not out",
    "obstructing the field",
    "hit the ball twice",
    "handled the ball",
    "timed out",
)

# Kinds credited to the bowler by the normalized source (bowler_credited=true).
# This mirrors the ingestion rule: bowled, caught, caught and bowled, hit
# wicket, lbw, stumped. All other kinds are non-bowler-credited.
BOWLER_CREDITED_KINDS: frozenset[str] = frozenset(
    {"bowled", "caught", "caught and bowled", "hit wicket", "lbw", "stumped"}
)

# Per-(snapshot_id, format) cached matrix: year -> {kind: count}.
# In-memory only; keyed by snapshot id so a changed snapshot never reuses data.
_CACHE: dict[tuple[str, str], dict[int, dict[str, int]]] = {}
_CACHE_LOCK = RLock()


def clear_dismissal_cache() -> None:
    """Drop every cached dismissal aggregation (used by tests and hot reloads)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def dismissal_cache_size() -> int:
    with _CACHE_LOCK:
        return len(_CACHE)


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


def _compute_year_kind_matrix(
    catalog: ParquetCatalog,
    format_filter: str,
) -> dict[int, dict[str, int]]:
    """Scan wickets for one format partition and group by year and kind."""
    matches = catalog.get_matches(
        formats=[format_filter],
        columns=["match_id", "format", "dates"],
    )
    years_by_match: dict[tuple[str, str], int] = {}
    for row in matches.to_dict(orient="records"):
        year = _first_date_year(row.get("dates"))
        if year is None:
            continue
        years_by_match[(row.get("format"), str(row.get("match_id")))] = year

    innings = catalog.get_innings(
        formats=[format_filter],
        columns=["match_id", "format", "innings_order", "super_over"],
    )
    super_over_keys: set[tuple[str, str, int]] = set()
    for row in innings.to_dict(orient="records"):
        if row.get("super_over") is True:
            super_over_keys.add(
                (
                    row.get("format"),
                    str(row.get("match_id")),
                    int(row.get("innings_order")),
                )
            )

    wickets = catalog.get_wickets(
        formats=[format_filter],
        columns=["match_id", "format", "innings_order", "kind"],
    )

    matrix: dict[int, dict[str, int]] = {}
    for row in wickets.to_dict(orient="records"):
        format_name = row.get("format")
        match_id = str(row.get("match_id"))
        try:
            innings_key = (format_name, match_id, int(row.get("innings_order")))
        except (TypeError, ValueError):
            continue
        if innings_key in super_over_keys:
            continue
        year = years_by_match.get((format_name, match_id))
        if year is None:
            continue
        kind = row.get("kind")
        if kind is None:
            continue
        bucket = matrix.setdefault(year, {})
        bucket[kind] = bucket.get(kind, 0) + 1
    return matrix


def _get_matrix(
    catalog: ParquetCatalog,
    format_filter: str,
) -> tuple[str, dict[int, dict[str, int]]]:
    """Return ``(snapshot_id, matrix)``, computing and caching on miss."""
    snapshot_id = catalog.snapshot_metadata().snapshot_id
    cache_key = (snapshot_id, format_filter)
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
    if cached is not None:
        return snapshot_id, cached
    matrix = _compute_year_kind_matrix(catalog, format_filter)
    with _CACHE_LOCK:
        _CACHE[cache_key] = matrix
    return snapshot_id, matrix


def _merge_matrices(
    matrices: list[dict[int, dict[str, int]]],
) -> dict[int, dict[str, int]]:
    merged: dict[int, dict[str, int]] = {}
    for matrix in matrices:
        for year, kinds in matrix.items():
            bucket = merged.setdefault(year, {})
            for kind, count in kinds.items():
                bucket[kind] = bucket.get(kind, 0) + count
    return merged


def _build_dismissal_items(
    counts: dict[str, int],
) -> tuple[list[DismissalItem], int]:
    total = sum(counts.values())
    ordered_kinds = list(SOURCE_DISMISSAL_KINDS)
    for kind in sorted(counts):
        if kind not in ordered_kinds:
            ordered_kinds.append(kind)
    items: list[DismissalItem] = []
    for kind in ordered_kinds:
        count = counts.get(kind, 0)
        share = (count / total) if total > 0 else None
        items.append(
            DismissalItem(
                kind=kind,
                count=count,
                share=share,
                bowler_credited=kind in BOWLER_CREDITED_KINDS,
            )
        )
    items.sort(key=lambda item: (-item.count, SOURCE_DISMISSAL_KINDS.index(item.kind)))
    return items, total


def get_dismissal_analytics(
    *,
    format_filter: AnalyticsFormat,
    start_year: int | None,
    end_year: int | None,
    catalog: ParquetCatalog | None = None,
    today: date | None = None,
) -> DismissalAnalyticsResponse:
    """Return the dismissal-kind distribution for the requested filters."""
    validate_year_range(start_year, end_year)
    resolved_catalog = resolve_catalog(catalog)

    formats = resolve_formats(format_filter)
    try:
        matrices = [
            _get_matrix(resolved_catalog, fmt)[1]
            for fmt in formats
        ]
    except AnalyticsDataUnavailableError:
        raise
    except Exception as error:
        raise AnalyticsDataUnavailableError(
            "Dismissal source data unavailable"
        ) from error

    matrix = _merge_matrices(matrices)
    coverage_start = min(matrix) if matrix else None
    coverage_end = max(matrix) if matrix else None

    effective_start: int | None = None
    effective_end: int | None = None
    counts: dict[str, int] = {}
    if coverage_start is not None and coverage_end is not None:
        effective_start = coverage_start if start_year is None else max(start_year, coverage_start)
        effective_end = coverage_end if end_year is None else min(end_year, coverage_end)
        if effective_start <= effective_end:
            for year, kinds in matrix.items():
                if year < effective_start or year > effective_end:
                    continue
                for kind, count in kinds.items():
                    counts[kind] = counts.get(kind, 0) + count
        else:
            effective_start = None
            effective_end = None

    items, total = _build_dismissal_items(counts)
    if total == 0:
        effective_start = None
        effective_end = None

    as_of = today or catalog_latest_match_date(resolved_catalog) or today_utc()
    partial_years: list[int] = []
    if coverage_end is not None and as_of.year <= coverage_end:
        partial_years = [coverage_end]

    coverage = build_coverage(
        coverage_start_year=coverage_start,
        coverage_end_year=coverage_end,
        first_year=effective_start,
        last_year=effective_end,
        as_of=as_of,
        partial_years=partial_years,
    )

    return DismissalAnalyticsResponse(
        filters=HistoricalFilters(
            format=format_filter,
            start_year=start_year,
            end_year=end_year,
        ),
        items=items,
        total_dismissals=total,
        coverage=coverage,
    )
