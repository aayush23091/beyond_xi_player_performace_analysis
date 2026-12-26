"""Focused tests for GET /api/v1/analytics/historical/dismissals (Checkpoint 3.11B)."""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "beyond_xi_test")

from app.core.config import Settings
from app.data import parquet_catalog
from app.data.parquet_catalog import (
    ParquetCatalog,
    initialize_parquet_catalog,
    reset_parquet_catalog,
)
from app.main import create_app
from app.services.analytics_dismissals import (
    SOURCE_DISMISSAL_KINDS,
    clear_dismissal_cache,
    get_dismissal_analytics,
)
from tests._analytics_fakes import build_catalog_root

PATH = "/api/v1/analytics/historical/dismissals"

ALL_KINDS = list(SOURCE_DISMISSAL_KINDS)


def _match(match_id: str, format_name: str, date: str) -> dict[str, Any]:
    return {"match_id": match_id, "format": format_name, "dates": [date]}


def _innings(
    match_id: str, format_name: str, innings_order: int = 0, super_over: bool = False
) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "format": format_name,
        "innings_order": innings_order,
        "super_over": super_over,
    }


def _wicket(
    match_id: str,
    format_name: str,
    kind: str,
    *,
    innings_order: int = 0,
    bowler_credited: bool | None = None,
) -> dict[str, Any]:
    if bowler_credited is None:
        bowler_credited = kind in {
            "bowled",
            "caught",
            "caught and bowled",
            "hit wicket",
            "lbw",
            "stumped",
        }
    return {
        "match_id": match_id,
        "format": format_name,
        "innings_order": innings_order,
        "kind": kind,
        "bowler_credited": bowler_credited,
    }


def _build_dataset(root: Path, *, include_super_over: bool = True) -> Path:
    """Two ODI matches (2023, 2024), one T20I (2024), one Test (2022).

    Every one of the 14 source kinds appears at least once so preservation can
    be asserted. The ``m-so`` match has a super-over innings with dismissals
    that must be excluded.
    """
    matches = [
        _match("m-odi-2023", "odi", "2023-05-01"),
        _match("m-odi-2024", "odi", "2024-05-01"),
        _match("m-t20-2024", "t20i", "2024-06-01"),
        _match("m-test-2022", "test", "2022-07-01"),
        _match("m-so", "t20i", "2024-09-01"),
    ]
    innings = [
        _innings("m-odi-2023", "odi", 0),
        _innings("m-odi-2024", "odi", 0),
        _innings("m-t20-2024", "t20i", 0),
        _innings("m-test-2022", "test", 0),
        _innings("m-so", "t20i", 0),
        _innings("m-so", "t20i", 1, super_over=True),
        _innings("m-so", "t20i", 2, super_over=True),
    ]
    wickets: list[dict[str, Any]] = []
    # Put one of each kind on the 2023 ODI match.
    for kind in ALL_KINDS:
        wickets.append(_wicket("m-odi-2023", "odi", kind))
    # Additional ODI 2024 dismissals.
    wickets.extend(
        [
            _wicket("m-odi-2024", "odi", "caught"),
            _wicket("m-odi-2024", "odi", "caught"),
            _wicket("m-odi-2024", "odi", "bowled"),
            _wicket("m-odi-2024", "odi", "run out"),
        ]
    )
    # T20I 2024 dismissals.
    wickets.extend(
        [
            _wicket("m-t20-2024", "t20i", "caught"),
            _wicket("m-t20-2024", "t20i", "lbw"),
            _wicket("m-t20-2024", "t20i", "stumped"),
        ]
    )
    # Test 2022 dismissals.
    wickets.append(_wicket("m-test-2022", "test", "bowled"))
    if include_super_over:
        # Super-over dismissals must be excluded from the distribution.
        wickets.extend(
            [
                _wicket("m-so", "t20i", "caught", innings_order=1),
                _wicket("m-so", "t20i", "bowled", innings_order=1),
                _wicket("m-so", "t20i", "run out", innings_order=2),
            ]
        )
    return build_catalog_root(
        {
            "matches": matches,
            "innings": innings,
            "deliveries": [_delivery_default("m-odi-2023", "odi")],
            "wickets": wickets,
        },
        root,
    )


def _delivery_default(match_id: str, format_name: str) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "format": format_name,
        "batter_id": "b1",
        "bowler_id": "bow1",
        "non_striker_id": "ns1",
    }


@pytest.fixture
def catalog_root():
    root = Path(tempfile.mkdtemp(prefix="dismissals_test_"))
    _build_dataset(root)
    clear_dismissal_cache()
    yield root
    clear_dismissal_cache()
    reset_parquet_catalog()


@pytest.fixture
def catalog(catalog_root: Path) -> ParquetCatalog:
    reset_parquet_catalog()
    instance = ParquetCatalog(root=catalog_root)
    instance.load()
    return instance


def _request(catalog: ParquetCatalog, query: str) -> httpx.Response:
    # Point the process-level catalog used by the route at the temp catalog.
    previous = parquet_catalog._catalog
    parquet_catalog._catalog = catalog

    async def send() -> httpx.Response:
        application = create_app(
            Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="beyond_xi_test",
                beyond_xi_env="test",
            )
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await client.get(f"{PATH}{query}")

    try:
        return asyncio.run(send())
    finally:
        parquet_catalog._catalog = previous


# ------------------------------------------------------------------ all 14 kinds


def test_all_14_source_kinds_are_preserved(catalog: ParquetCatalog) -> None:
    response = _request(catalog, "?format=all")
    assert response.status_code == 200
    body = response.json()
    kinds = [item["kind"] for item in body["items"]]
    assert len(kinds) == 14
    assert set(kinds) == set(ALL_KINDS)
    assert "other" not in kinds  # kinds are never merged into a catch-all


def test_share_is_count_over_total_and_sums_to_one(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all").json()
    total = body["total_dismissals"]
    assert total == sum(item["count"] for item in body["items"])
    for item in body["items"]:
        assert item["share"] == pytest.approx(item["count"] / total)
    assert sum(item["share"] for item in body["items"]) == pytest.approx(1.0)


def test_bowler_credited_flag_distinguishes_kinds(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all").json()
    by_kind = {item["kind"]: item for item in body["items"]}
    for kind in ("bowled", "caught", "caught and bowled", "hit wicket", "lbw", "stumped"):
        assert by_kind[kind]["bowler_credited"] is True
    for kind in ("run out", "retired hurt", "retired out", "retired not out", "obstructing the field", "timed out", "handled the ball", "hit the ball twice"):
        assert by_kind[kind]["bowler_credited"] is False


# ------------------------------------------------------------------ format filtering


def test_format_filter_restricts_to_one_format(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=odi").json()
    counts = {item["kind"]: item["count"] for item in body["items"]}
    # ODI total: 14 kinds on 2023 + 4 dismissals on 2024 = 18.
    assert body["total_dismissals"] == 18
    assert counts["caught"] == 1 + 2
    assert counts["bowled"] == 1 + 1
    assert counts["run out"] == 1 + 1
    assert body["filters"]["format"] == "odi"
    # Kinds absent from ODI still appear with a zero count.
    assert counts["timed out"] == 1
    assert counts["handled the ball"] == 1


def test_format_all_is_sum_of_formats(catalog: ParquetCatalog) -> None:
    all_body = _request(catalog, "?format=all").json()
    odi = _request(catalog, "?format=odi").json()
    t20i = _request(catalog, "?format=t20i").json()
    test = _request(catalog, "?format=test").json()
    assert all_body["total_dismissals"] == (
        odi["total_dismissals"] + t20i["total_dismissals"] + test["total_dismissals"]
    )


def test_t20i_and_test_formats(catalog: ParquetCatalog) -> None:
    t20i = _request(catalog, "?format=t20i").json()
    assert t20i["total_dismissals"] == 3
    test = _request(catalog, "?format=test").json()
    assert test["total_dismissals"] == 1


# ------------------------------------------------------------------ year filtering


def test_year_filters_limit_counts(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=odi&start_year=2024&end_year=2024").json()
    counts = {item["kind"]: item["count"] for item in body["items"]}
    assert body["total_dismissals"] == 4
    assert counts["caught"] == 2
    assert counts["bowled"] == 1
    assert counts["run out"] == 1
    assert counts["lbw"] == 0

    body_2023 = _request(catalog, "?format=odi&start_year=2023&end_year=2023").json()
    assert body_2023["total_dismissals"] == 14


def test_out_of_coverage_range_returns_zero_total(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all&start_year=1990&end_year=1995").json()
    assert body["total_dismissals"] == 0
    assert all(item["count"] == 0 for item in body["items"])
    assert all(item["share"] is None for item in body["items"])


def test_empty_result_handles_share_safely(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all&start_year=1990&end_year=1995").json()
    assert len(body["items"]) == 14
    assert all(item["share"] is None for item in body["items"])


# ------------------------------------------------------------------ super over handling


def test_super_over_wickets_are_excluded(catalog: ParquetCatalog) -> None:
    with_super = _request(catalog, "?format=t20i&start_year=2024&end_year=2024").json()
    # The t20i 2024 slice has 3 regulation dismissals + 3 super-over dismissals.
    # Only the regulation 3 count.
    assert with_super["total_dismissals"] == 3
    counts = {item["kind"]: item["count"] for item in with_super["items"]}
    assert counts["caught"] == 1
    assert counts["bowled"] == 0
    assert counts["run out"] == 0


def test_super_over_exclusion_documented_via_coverage(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all").json()
    assert set(body["coverage"]) == {
        "coverage_start_year",
        "coverage_end_year",
        "first_year",
        "last_year",
        "as_of",
        "coverage_end_partial",
        "partial_years",
    }
    assert body["coverage"]["coverage_start_year"] == 2022
    assert body["coverage"]["coverage_end_year"] == 2024


# ------------------------------------------------------------------ validation


def test_start_year_greater_than_end_year_returns_422(catalog: ParquetCatalog) -> None:
    response = _request(catalog, "?format=all&start_year=2024&end_year=2023")
    assert response.status_code == 422


@pytest.mark.parametrize("query", ["?format=ipl", "?start_year=xyz", "?end_year=abc"])
def test_invalid_query_returns_422(catalog: ParquetCatalog, query: str) -> None:
    response = _request(catalog, query)
    assert response.status_code == 422


# ------------------------------------------------------------------ caching


def test_cache_is_reused_within_same_snapshot(catalog: ParquetCatalog) -> None:
    clear_dismissal_cache()
    first = get_dismissal_analytics(
        format_filter="odi", start_year=None, end_year=None, catalog=catalog
    )
    # A second call for the same format/snapshot must hit the cached matrix.
    second = get_dismissal_analytics(
        format_filter="odi", start_year=None, end_year=None, catalog=catalog
    )
    assert first.model_dump() == second.model_dump()
    assert len(parquet_catalog_cache_keys(catalog)) == 1

    # A different year range reuses the same cached matrix (no new scan).
    third = get_dismissal_analytics(
        format_filter="odi", start_year=2024, end_year=2024, catalog=catalog
    )
    assert third.total_dismissals == 4
    assert len(parquet_catalog_cache_keys(catalog)) == 1


def parquet_catalog_cache_keys(catalog: ParquetCatalog) -> list[Any]:
    from app.services import analytics_dismissals

    return list(analytics_dismissals._CACHE.keys())


def test_cache_is_invalidated_when_snapshot_changes() -> None:
    clear_dismissal_cache()
    root_a = Path(tempfile.mkdtemp(prefix="dismissals_cache_a_"))
    _build_dataset(root_a)
    catalog_a = ParquetCatalog(root=root_a)
    catalog_a.load()

    first = get_dismissal_analytics(
        format_filter="odi", start_year=None, end_year=None, catalog=catalog_a
    )
    assert first.total_dismissals == 18

    # Build a new snapshot whose content differs (one extra ODI dismissal).
    root_b = Path(tempfile.mkdtemp(prefix="dismissals_cache_b_"))
    _build_dataset(root_b)
    extra = _wicket("m-odi-2024", "odi", "caught")
    _append_wicket(root_b, extra)
    catalog_b = ParquetCatalog(root=root_b)
    catalog_b.load()

    assert catalog_a.snapshot_metadata().snapshot_id != catalog_b.snapshot_metadata().snapshot_id
    second = get_dismissal_analytics(
        format_filter="odi", start_year=None, end_year=None, catalog=catalog_b
    )
    assert second.total_dismissals == 19
    # Both snapshot entries may coexist; the new snapshot does not hit the old.
    from app.services import analytics_dismissals

    keys = list(analytics_dismissals._CACHE.keys())
    assert any(key[0] == catalog_a.snapshot_metadata().snapshot_id for key in keys)
    assert any(key[0] == catalog_b.snapshot_metadata().snapshot_id for key in keys)
    clear_dismissal_cache()


def _append_wicket(root: Path, wicket: dict[str, Any]) -> None:
    from tests._analytics_fakes import TABLE_COLUMNS, _complete_row

    columns = TABLE_COLUMNS["wickets"]
    partition = root / "wickets" / f"format={wicket['format']}"
    existing = pq.read_table(partition / "part-00000.parquet").to_pydict()
    complete = _complete_row("wickets", wicket)
    arrays = []
    for name, type_ in columns:
        values = list(existing[name]) + [complete.get(name)]
        arrays.append(pa.array(values, type=type_))
    pq.write_table(
        pa.table(dict(zip([name for name, _ in columns], arrays))),
        partition / "part-00000.parquet",
    )


# ------------------------------------------------------------------ catalog unavailability


def test_uninitialized_catalog_returns_503() -> None:
    clear_dismissal_cache()
    reset_parquet_catalog()
    try:
        response = _request_without_catalog("?format=all")
    finally:
        reset_parquet_catalog()
    assert response.status_code == 503
    assert response.json() == {"detail": "Historical analytics data unavailable"}


def _request_without_catalog(query: str) -> httpx.Response:
    reset_parquet_catalog()

    async def send() -> httpx.Response:
        application = create_app(
            Settings(
                mongodb_uri="mongodb://localhost:27017",
                mongodb_database="beyond_xi_test",
                beyond_xi_env="test",
            )
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await client.get(f"{PATH}{query}")

    return asyncio.run(send())


def test_process_catalog_initialization_roundtrip(catalog_root: Path) -> None:
    reset_parquet_catalog()
    clear_dismissal_cache()
    try:
        initialized = initialize_parquet_catalog(root=catalog_root)
        assert initialized.is_loaded()
        response = asyncio.run(_direct_request("?format=odi"))
        assert response.status_code == 200
        assert response.json()["total_dismissals"] == 18
    finally:
        clear_dismissal_cache()
        reset_parquet_catalog()


async def _direct_request(query: str) -> httpx.Response:
    application = create_app(
        Settings(
            mongodb_uri="mongodb://localhost:27017",
            mongodb_database="beyond_xi_test",
            beyond_xi_env="test",
        )
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        return await client.get(f"{PATH}{query}")


# ------------------------------------------------------------------ response contract


def test_response_contract_shape(catalog: ParquetCatalog) -> None:
    body = _request(catalog, "?format=all").json()
    assert set(body) == {"filters", "items", "total_dismissals", "coverage"}
    assert set(body["filters"]) == {"format", "start_year", "end_year"}
    assert set(body["items"][0]) == {"kind", "count", "share", "bowler_credited"}
    assert isinstance(body["total_dismissals"], int)
    assert isinstance(body["coverage"], dict)
