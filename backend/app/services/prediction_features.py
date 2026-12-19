"""Online point-in-time feature builder for batting-runs predictions.

Checkpoint 2.2: builds exactly the 24 raw predictor columns in
``PREDICTOR_COLUMNS`` order from ``prediction_features.engine`` for one
player's upcoming innings, using only historical evidence strictly before the
requested match start date.

The service depends only on the read-only
:class:`app.data.parquet_catalog.ParquetCatalog` (Checkpoint 2.1). It knows
nothing about MongoDB, HTTP, model inference, SHAP, or persistence.

The predictor contract and the training calculation helpers are imported from
the canonical offline implementation rather than duplicated, so the online
row is guaranteed to share `prediction_features.engine`'s definitions of
runs, outs, balls faced, strike rate, population variance, ordering, cutoff,
and null handling.
"""

from __future__ import annotations

import logging
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

# The `prediction_features` package lives at the repository root, outside the
# backend package. Make it importable from here so this service derives the
# predictor contract and training helpers from the canonical definition
# instead of maintaining a divergent duplicate.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.data.parquet_catalog import ParquetCatalog  # noqa: E402

from prediction_features.engine import (  # noqa: E402
    FORMAT_NAMES,
    PREDICTOR_COLUMNS,
    _OUT_DISMISSALS,
    _ball_faced,
    _opposition,
    _source_dates,
)

logger = logging.getLogger(__name__)

# Deterministic implementation identifier for provenance. The repository has
# no project-wide version file, so this module pins its own builder version.
BUILDER_VERSION = "prediction_features.online.2.2.0"

# Columns projected from each normalized table. Small projections keep the
# per-prediction working set small: deliveries are filtered by player and
# format before they leave the catalog accessor, and only the columns needed
# for the feature calculation are materialized.
_DELIVERY_COLUMNS: tuple[str, ...] = (
    "match_id",
    "innings_order",
    "batter_id",
    "non_striker_id",
    "batter_runs",
    "extras_json",
)
_INNINGS_COLUMNS: tuple[str, ...] = (
    "match_id",
    "innings_order",
    "team_id",
    "super_over",
)
_MATCH_COLUMNS: tuple[str, ...] = (
    "match_id",
    "dates",
    "team_names",
    "gender",
    "venue_id",
    "venue",
    "revision",
)
_WICKET_COLUMNS: tuple[str, ...] = (
    "match_id",
    "innings_order",
    "player_out_id",
    "kind",
)


def _native_record(row: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a pandas record to pure Python values.

    Catalog accessors return pandas DataFrames; ``to_dict(orient="records")``
    leaves numpy scalars (``np.int64``) and nulls (``NaN``) in place, which
    would break the canonical training helpers that check ``isinstance(value,
    int)`` and ``value is None``. List columns (e.g. ``dates``) also arrive as
    numpy arrays and must become Python lists.
    """

    def native(value: Any) -> Any:
        if isinstance(value, np.ndarray):
            return [native(v) for v in value]
        if isinstance(value, (list, tuple)):
            return [native(v) for v in value]
        if isinstance(value, np.generic):
            value = value.item()
        if value is None or value is pd.NA:
            return None
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
        return value

    return {column: native(value) for column, value in row.items()}


class PredictionFeatureError(Exception):
    """Base error for the online feature builder."""


class PredictionValidationError(PredictionFeatureError, ValueError):
    """The prediction context failed validation before feature calculation."""


@dataclass(frozen=True)
class PredictionContext:
    """Validated input for one online feature row.

    `match_start_date` may be supplied as a `date` or an ISO calendar-date
    string and is normalized to a `date`. `innings_number` is the one-based
    source match innings position (a predictor itself). `opposition_team_id`
    is the exact source team name (not a canonical team ID). Venue fields are
    accepted as a null pair or a validated source ID/name pair.
    """

    player_id: str
    format: str
    match_start_date: date | str
    innings_number: int
    opposition_team_id: str | None = None
    venue_id: str | None = None
    venue_name: str | None = None


@dataclass(frozen=True)
class FeatureResult:
    """One raw predictor row plus separate provenance metadata."""

    features: dict[str, Any]
    provenance: dict[str, Any]

    def feature_values(self) -> list[Any]:
        """Predictor values in the exact training column order."""
        return [self.features[column] for column in PREDICTOR_COLUMNS]


def _parse_match_date(value: Any) -> date:
    """Parse the request date as a real calendar date, or raise validation error."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise PredictionValidationError("match_start_date is required")
        try:
            return date.fromisoformat(text)
        except ValueError as exc:
            raise PredictionValidationError(
                f"Invalid match_start_date {value!r}: must be a calendar date in ISO 8601 format (YYYY-MM-DD)"
            ) from exc
    raise PredictionValidationError(
        f"Invalid match_start_date {value!r}: must be a date or ISO 8601 date string"
    )


def _validate_context(context: PredictionContext) -> None:
    if not isinstance(context.player_id, str) or not context.player_id:
        raise PredictionValidationError("player_id must be a non-empty string")
    if context.format not in FORMAT_NAMES:
        raise PredictionValidationError(
            f"Unsupported format {context.format!r}; supported: {', '.join(FORMAT_NAMES)}"
        )
    if isinstance(context.innings_number, bool) or not isinstance(
        context.innings_number, int
    ) or context.innings_number < 1:
        raise PredictionValidationError(
            "innings_number must be an integer greater than zero"
        )
    if context.opposition_team_id is not None:
        if not isinstance(context.opposition_team_id, str) or not context.opposition_team_id:
            raise PredictionValidationError(
                "opposition_team_id must be a non-empty source team name or null"
            )
    if (context.venue_id is None) != (context.venue_name is None):
        raise PredictionValidationError(
            "venue_id and venue_name must be supplied together, or both left null"
        )


class PredictionFeatureBuilder:
    """Builds one point-in-time raw feature row per prediction context.

    All historical calculations use completed matches with
    ``historical_match_end_date < match_start_date`` strictly. The current
    match is never part of history; the catalog has no future fixtures, so a
    future match start date simply yields an empty (cold-start) history.
    """

    def __init__(self, catalog: ParquetCatalog) -> None:
        if not isinstance(catalog, ParquetCatalog):
            raise PredictionFeatureError("catalog must be a ParquetCatalog instance")
        if not catalog.is_loaded():
            raise PredictionFeatureError(
                "Parquet catalog is not initialized. Call load() first."
            )
        self._catalog = catalog

    # ---------------------------------------------------------------- public

    def build_features(self, context: PredictionContext) -> FeatureResult:
        """Return the 24-column raw feature row and separate provenance.

        Validation (format, player, date, innings number, venue pair) runs
        before any historical data is read or calculated.
        """
        _validate_context(context)
        match_start_date = _parse_match_date(context.match_start_date)
        cutoff = match_start_date

        canonical_venue_id, canonical_venue_name = self._resolve_venue(context)

        # Retrieval is scoped by format and player and uses column
        # projections; the deliveries table is never loaded wholesale.
        delivery_rows = self._catalog.get_deliveries(
            player_id=context.player_id,
            formats=[context.format],
            columns=list(_DELIVERY_COLUMNS),
        ).to_dict(orient="records")
        candidate_match_ids = sorted({str(row["match_id"]) for row in delivery_rows})

        if candidate_match_ids:
            matches = self._catalog.get_matches(
                match_ids=candidate_match_ids,
                formats=[context.format],
                columns=list(_MATCH_COLUMNS),
            ).to_dict(orient="records")
            innings_rows = self._catalog.get_innings(
                match_ids=candidate_match_ids,
                formats=[context.format],
                columns=list(_INNINGS_COLUMNS),
            ).to_dict(orient="records")
            wickets = self._catalog.get_wickets(
                player_id=context.player_id,
                formats=[context.format],
                columns=list(_WICKET_COLUMNS),
            ).to_dict(orient="records")
        else:
            # Cold start: the player has no batting evidence in this format.
            matches, innings_rows, wickets = [], [], []

        # Normalize pandas/numpy values to pure Python so the canonical
        # training helpers see the same types they were written for.
        delivery_rows = [_native_record(row) for row in delivery_rows]
        matches = [_native_record(row) for row in matches]
        innings_rows = [_native_record(row) for row in innings_rows]
        wickets = [_native_record(row) for row in wickets]

        history = self._eligible_history(
            context.player_id,
            context.format,
            cutoff,
            delivery_rows,
            matches,
            innings_rows,
            wickets,
        )

        features = self._calculate_features(
            context=context,
            cutoff=cutoff,
            history=history,
            venue_id=canonical_venue_id,
            venue_name=canonical_venue_name,
        )

        provenance = self._provenance(
            context=context,
            cutoff=cutoff,
            history_size=len(history),
        )
        return FeatureResult(features=features, provenance=provenance)

    def latest_source_end_date(self) -> date | None:
        """Return the latest fully ingested source match end date.

        Delegates to the catalog. ``None`` means the source date metadata is
        missing or invalid and the forward-only rule cannot be verified.
        """
        return self._catalog.latest_match_end_date()

    def validate_forward_only(self, context: PredictionContext) -> None:
        """Enforce the approved forward-only date contract.

        The prediction start date must be strictly later than the latest fully
        ingested source match end date (see
        ``docs/prediction_contract_decision.md``). A prediction dated on or
        before the latest source date would be backtesting rather than a forward
        prediction, which is not a v1 capability.

        Dates are compared as calendar dates (``datetime.date``) with no
        timezone component, matching the request ``match_start_date`` semantics.

        Raises:
            PredictionValidationError: if the start date is not strictly after
                the latest source end date, or if the latest source end date
                cannot be determined (missing/invalid source date metadata).
        """
        match_start = _parse_match_date(context.match_start_date)
        latest_source_end = self.latest_source_end_date()
        if latest_source_end is None:
            raise PredictionValidationError(
                "Cannot validate forward-only date: latest ingested source "
                "match end date is missing or invalid"
            )
        if match_start <= latest_source_end:
            raise PredictionValidationError(
                f"match_start_date must be later than the latest ingested "
                f"source match end date ({latest_source_end.isoformat()})"
            )

    # -------------------------------------------------------- venue validation

    def _resolve_venue(
        self, context: PredictionContext
    ) -> tuple[str | None, str | None]:
        """Validate the venue pair against the canonical matches.parquet lookup.

        Returns the canonical (venue_id, venue_name) pair, or (None, None)
        when both are null. Inconsistent or one-sided pairs are rejected.
        """
        if context.venue_id is None and context.venue_name is None:
            return None, None

        venues = self._catalog.get_venues(columns=["venue", "venue_id"])
        if venues.empty:
            raise PredictionValidationError(
                "Canonical venue source is empty; cannot validate venue context"
            )

        mask = (venues["venue_id"] == context.venue_id) & (
            venues["venue"] == context.venue_name
        )
        pair = venues.loc[mask]
        if not pair.empty:
            return str(context.venue_id), str(context.venue_name)

        id_rows = venues.loc[venues["venue_id"] == context.venue_id]
        if not id_rows.empty:
            registered = str(id_rows.iloc[0]["venue"])
            raise PredictionValidationError(
                f"Inconsistent venue ID/name pair: venue_id {context.venue_id!r} "
                f"is registered as {registered!r}, not {context.venue_name!r}"
            )
        raise PredictionValidationError(
            f"Venue ID/name pair not found in canonical venue source: "
            f"venue_id={context.venue_id!r}, venue_name={context.venue_name!r}"
        )

    # ---------------------------------------------------------- history build

    def _eligible_history(
        self,
        player_id: str,
        format_name: str,
        cutoff: date,
        deliveries: list[dict[str, Any]],
        matches: list[dict[str, Any]],
        innings_rows: list[dict[str, Any]],
        wickets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Reproduce the training engine's eligible-innings calculation for one
        player and format, restricted to this player's participation evidence.

        Mirrors ``prediction_features.engine.build_format_features``:
        participation is established by striker/non-striker deliveries (and by
        dismissals), runs and balls-faced come from the striker's deliveries,
        outs come from recognized wicket kinds, and an innings is eligible only
        for a men's, non-super-over match with complete runs evidence and valid
        dates.
        """
        match_by_id: dict[str, dict[str, Any]] = {
            str(row["match_id"]): row for row in matches
        }
        innings_by_key: dict[tuple[str, int], dict[str, Any]] = {
            (str(row["match_id"]), int(row["innings_order"])): row for row in innings_rows
        }

        aggregates: dict[tuple[str, int], dict[str, Any]] = {}
        for row in deliveries:
            match_id = str(row["match_id"])
            innings_order = int(row["innings_order"])
            key = (match_id, innings_order)
            agg = aggregates.setdefault(
                key,
                {
                    "runs": 0,
                    "runs_complete": True,
                    "balls_faced": 0,
                    "balls_complete": True,
                    "out": False,
                },
            )
            batter_id = row.get("batter_id")
            non_striker_id = row.get("non_striker_id")
            is_batter = isinstance(batter_id, str) and batter_id == player_id
            is_non_striker = isinstance(non_striker_id, str) and non_striker_id == player_id
            if not (is_batter or is_non_striker):
                # Bowler-only deliveries establish no batting participation.
                continue
            if is_batter:
                runs = row.get("batter_runs")
                if isinstance(runs, int) and not isinstance(runs, bool):
                    agg["runs"] += int(runs)
                else:
                    agg["runs_complete"] = False
                faced = _ball_faced({"extras_json": row.get("extras_json")})
                if faced is True:
                    agg["balls_faced"] += 1
                elif faced is None:
                    agg["balls_complete"] = False

        for row in wickets:
            if row.get("player_out_id") != player_id:
                continue
            key = (str(row["match_id"]), int(row["innings_order"]))
            agg = aggregates.setdefault(
                key,
                {
                    "runs": 0,
                    "runs_complete": True,
                    "balls_faced": 0,
                    "balls_complete": True,
                    "out": False,
                },
            )
            kind = row.get("kind")
            if kind in _OUT_DISMISSALS:
                agg["out"] = True
            # retired hurt / retired not out / unrecognized kinds stay not out,
            # exactly as in the training engine.

        eligible: list[dict[str, Any]] = []
        for (match_id, innings_order), agg in aggregates.items():
            match = match_by_id.get(match_id)
            if match is None:
                continue
            if match.get("gender") != "male":
                continue
            inning = innings_by_key.get((match_id, innings_order))
            if inning is None:
                continue
            if inning.get("super_over") is True:
                continue
            start_date, end_date = _source_dates(match)
            if start_date is None or end_date is None:
                continue
            if end_date < start_date:
                # Malformed historical match: its end precedes its start, so it
                # cannot represent a completed innings window. Exclude it from
                # every historical feature while keeping the strict cutoff.
                continue
            if not agg["runs_complete"]:
                continue
            eligible.append(
                {
                    **agg,
                    "format": format_name,
                    "match_id": match_id,
                    "innings_order": innings_order,
                    "player_id": player_id,
                    "start_date": start_date,
                    "end_date": end_date,
                    "opposition": _opposition(match, inning.get("team_id")),
                    "venue_id": match.get("venue_id"),
                }
            )

        # Training ordering: match end date, then start date, match ID,
        # innings order. The strict cutoff excludes same-day and future
        # matches; the same match can never qualify because its end date is
        # never earlier than its own start date.
        eligible.sort(
            key=lambda item: (
                item["end_date"],
                item["start_date"],
                item["match_id"],
                item["innings_order"],
            )
        )
        return [item for item in eligible if item["end_date"] < cutoff]

    # ------------------------------------------------------ feature calculation

    def _calculate_features(
        self,
        context: PredictionContext,
        cutoff: date,
        history: list[dict[str, Any]],
        venue_id: str | None,
        venue_name: str | None,
    ) -> dict[str, Any]:
        current_opposition = context.opposition_team_id
        opposition_history = (
            [
                item
                for item in history
                if current_opposition is not None
                and item["opposition"] == current_opposition
            ]
            if current_opposition is not None
            else []
        )
        venue_history = (
            [
                item
                for item in history
                if venue_id is not None and item["venue_id"] == venue_id
            ]
            if venue_id is not None
            else []
        )

        runs = [item["runs"] for item in history]
        prior_balls = (
            sum(item["balls_faced"] for item in history)
            if all(item["balls_complete"] for item in history)
            else None
        )
        prior_outs = sum(item["out"] for item in history)

        def rolling_values(window_size: int) -> tuple[Any, ...]:
            if len(history) < window_size:
                return (None,) * 6
            window = history[-window_size:]
            window_runs = [item["runs"] for item in window]
            mean = sum(window_runs) / window_size
            variance = sum((value - mean) ** 2 for value in window_runs) / window_size
            balls = (
                sum(item["balls_faced"] for item in window)
                if all(item["balls_complete"] for item in window)
                else None
            )
            strike_rate = (
                100 * sum(window_runs) / balls
                if balls is not None and balls > 0
                else None
            )
            return mean, math.sqrt(variance), variance, strike_rate, balls, window

        rolling_5 = rolling_values(5)
        rolling_10 = rolling_values(10)
        latest = history[-1] if history else None
        days_since = (
            (cutoff - latest["start_date"]).days
            if latest is not None
            else None
        )

        row_values: dict[str, Any] = {
            "innings_number": context.innings_number,
            "opposition_team_id": current_opposition,
            "venue_id": venue_id,
            "venue_name": venue_name,
            "prior_format_innings": len(history),
            "prior_format_runs": sum(runs),
            "prior_format_outs": prior_outs,
            "prior_format_balls_faced": prior_balls,
            "prior_runs_last_innings": latest["runs"] if latest is not None else None,
            "runs_mean_last_5": rolling_5[0],
            "runs_mean_last_10": rolling_10[0],
            "runs_stddev_last_5": rolling_5[1],
            "runs_variance_last_5": rolling_5[2],
            "runs_stddev_last_10": rolling_10[1],
            "runs_variance_last_10": rolling_10[2],
            "strike_rate_last_5": rolling_5[3],
            "strike_rate_last_10": rolling_10[3],
            "career_average_before": (
                sum(runs) / prior_outs if prior_outs > 0 else None
            ),
            "career_strike_rate_before": (
                100 * sum(runs) / prior_balls
                if prior_balls is not None and prior_balls > 0
                else None
            ),
            "opposition_innings_before": len(opposition_history),
            "opposition_runs_mean_before": (
                sum(item["runs"] for item in opposition_history)
                / len(opposition_history)
                if opposition_history
                else None
            ),
            "venue_innings_before": len(venue_history),
            "venue_runs_mean_before": (
                sum(item["runs"] for item in venue_history) / len(venue_history)
                if venue_history
                else None
            ),
            "days_since_previous_same_format_innings": days_since,
        }

        # Exactly the predictor contract, exactly in order, nothing else.
        return {column: row_values[column] for column in PREDICTOR_COLUMNS}

    # ------------------------------------------------------------ provenance

    def _provenance(
        self,
        context: PredictionContext,
        cutoff: date,
        history_size: int,
    ) -> dict[str, Any]:
        metadata = self._catalog.snapshot_metadata()
        return {
            "snapshot_id": metadata.snapshot_id,
            "source_root": metadata.source_root,
            "datasets": list(metadata.datasets),
            "format": context.format,
            "player_id": context.player_id,
            "match_start_date": cutoff.isoformat(),
            "history_cutoff_exclusive": cutoff.isoformat(),
            "cutoff_rule": "historical_match_end_date < match_start_date (strict; same-day and future matches excluded)",
            "history_innings_considered": history_size,
            "builder_version": BUILDER_VERSION,
        }


# ---------------------------------------------------------------------- convenience

def build_prediction_features(
    catalog: ParquetCatalog,
    player_id: str,
    format: str,
    match_start_date: date | str,
    innings_number: int,
    opposition_team_id: str | None = None,
    venue_id: str | None = None,
    venue_name: str | None = None,
) -> FeatureResult:
    """Convenience wrapper around :class:`PredictionFeatureBuilder`."""
    context = PredictionContext(
        player_id=player_id,
        format=format,
        match_start_date=match_start_date,
        innings_number=innings_number,
        opposition_team_id=opposition_team_id,
        venue_id=venue_id,
        venue_name=venue_name,
    )
    return PredictionFeatureBuilder(catalog).build_features(context)
