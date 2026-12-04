from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ChronologicalSplit:
    train: list[dict[str, Any]]
    validation: list[dict[str, Any]]
    test: list[dict[str, Any]]
    unseen_player_ids: frozenset[str]
    unseen_player_test: list[dict[str, Any]]


def _as_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"Invalid match_start_date: {value!r}")


def chronological_split(
    rows: Sequence[Mapping[str, Any]],
    *,
    validation_fraction: float = 0.15,
    test_fraction: float = 0.15,
    unseen_player_evaluation: bool = False,
) -> ChronologicalSplit:
    """Split observations chronologically by match; no preprocessing is fitted."""
    if not 0 < validation_fraction < 1:
        raise ValueError("validation_fraction must be between 0 and 1")
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between 0 and 1")
    if validation_fraction + test_fraction >= 1:
        raise ValueError("validation_fraction + test_fraction must be less than 1")

    copied_rows = [dict(row) for row in rows]
    matches: dict[str, list[dict[str, Any]]] = {}
    dates_by_match: dict[str, date] = {}
    for row in copied_rows:
        match_id = row.get("match_id")
        if not isinstance(match_id, str):
            raise ValueError(f"Missing string match_id: {match_id!r}")
        match_date = _as_date(row.get("match_start_date"))
        if match_id in dates_by_match and dates_by_match[match_id] != match_date:
            raise ValueError(f"Match {match_id} has inconsistent match_start_date")
        dates_by_match[match_id] = match_date
        matches.setdefault(match_id, []).append(row)

    ordered_matches = sorted(
        matches, key=lambda match_id: (dates_by_match[match_id], match_id)
    )
    count = len(ordered_matches)
    if count < 3:
        raise ValueError("At least three distinct matches are required")
    train_end = int(count * (1 - validation_fraction - test_fraction))
    validation_end = int(count * (1 - test_fraction))
    train_end = max(1, min(train_end, count - 2))
    validation_end = max(train_end + 1, min(validation_end, count - 1))
    train_ids = set(ordered_matches[:train_end])
    validation_ids = set(ordered_matches[train_end:validation_end])
    test_ids = set(ordered_matches[validation_end:])

    train = [row for match_id in ordered_matches if match_id in train_ids for row in matches[match_id]]
    validation = [
        row for match_id in ordered_matches if match_id in validation_ids for row in matches[match_id]
    ]
    test = [row for match_id in ordered_matches if match_id in test_ids for row in matches[match_id]]
    if train_ids & validation_ids or train_ids & test_ids or validation_ids & test_ids:
        raise AssertionError("A match appears in more than one split")

    unseen_player_ids: frozenset[str] = frozenset()
    unseen_player_test: list[dict[str, Any]] = []
    if unseen_player_evaluation:
        players_before_test = {row["player_id"] for row in train + validation}
        test_players = {row["player_id"] for row in test}
        unseen_player_ids = frozenset(test_players - players_before_test)
        unseen_player_test = [
            row for row in test if row["player_id"] in unseen_player_ids
        ]

    return ChronologicalSplit(
        train=train,
        validation=validation,
        test=test,
        unseen_player_ids=unseen_player_ids,
        unseen_player_test=unseen_player_test,
    )
