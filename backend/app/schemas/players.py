from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

PlayerCategory = Literal["batting", "bowling"]
PlayerSortOrder = Literal["asc", "desc"]
PlayerDirectoryFormat = Literal["all", "test", "odi", "t20i"]

# Category-specific default ranking metrics. ``runs`` is the default for
# batting lists and ``wickets`` for bowling lists. They are mapped to the
# stored statistics fields (``batting_runs`` / ``bowling_wickets``) by the
# service layer.
DEFAULT_SORT_BY: dict[str, str] = {
    "batting": "runs",
    "bowling": "wickets",
}
SORT_BY_BY_CATEGORY: dict[str, tuple[str, ...]] = {
    "batting": (
        "runs",
        "average",
        "strike_rate",
        "innings",
        "matches",
    ),
    "bowling": (
        "wickets",
        "average",
        "economy_rate",
        "strike_rate",
        "innings",
        "matches",
    ),
}


class PlayerProfileMetadata(BaseModel):
    """Verified biographical metadata. Missing values are ``None``, never guessed."""

    country: str | None = None
    date_of_birth: str | None = None
    playing_role: str | None = None
    batting_style: str | None = None
    bowling_style: str | None = None


class PlayerProfileProvenance(BaseModel):
    source: str | None = None
    source_id: str | None = None
    source_url: str | None = None
    verified_at: str | None = None


class PlayerResponse(BaseModel):
    player_id: str
    source_names: list[str]
    country: str | None = None
    date_of_birth: str | None = None
    playing_role: str | None = None
    batting_style: str | None = None
    bowling_style: str | None = None
    profile_source: str | None = None
    profile_source_id: str | None = None
    profile_verified_at: str | None = None
    # Verified Wikimedia Commons photograph, resolved by the enrichment
    # pipeline from Wikidata P18. All fields are nullable; missing values are
    # never invented.
    photo_url: str | None = None
    photo_source: str | None = None
    photo_source_url: str | None = None
    photo_license: str | None = None
    photo_license_url: str | None = None
    photo_attribution: str | None = None
    photo_description: str | None = None
    photo_verified_at: str | None = None


class PlayerRankingStatistics(BaseModel):
    """The stored ranking metric for the requested category and format.

    ``value`` is ``None`` when no statistics record exists for the player or
    the metric is unavailable. It is never replaced with zero.
    """

    metric: str | None = None
    value: float | None = None


class PlayerDirectoryItem(PlayerResponse):
    rank: int | None = None
    ranking: PlayerRankingStatistics | None = None


class PlayerDirectoryResponse(BaseModel):
    items: list[PlayerDirectoryItem]
    total_items: int
    limit: int
    offset: int
    category: PlayerCategory = "batting"
    format: PlayerDirectoryFormat = "all"
    sort_by: str = "runs"
    sort_order: PlayerSortOrder = "desc"
