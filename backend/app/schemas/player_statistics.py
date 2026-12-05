from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

PlayerFormat = Literal["test", "odi", "t20i"]
StatisticFormat = Literal["all", "test", "odi", "t20i"]
StatisticsScope = Literal["career", "format", "yearly", "opposition", "venue"]


class PlayerStatisticsRecord(BaseModel):
    player_id: str
    format: StatisticFormat
    year: int | None
    opposition: str | None
    venue_id: str | None
    venue: str | None
    super_over: bool
    matches: int | None
    batting_innings: int | None
    batting_runs: int | None
    batting_runs_complete: bool | None
    batting_balls_faced: int | None
    batting_balls_faced_complete: bool | None
    batting_outs: int | None
    batting_not_outs: int | None
    batting_average: float | None
    batting_strike_rate: float | None
    batting_highest_score: int | None
    batting_fifties: int | None
    batting_hundreds: int | None
    batting_ducks: int | None
    batting_fours: int | None
    batting_sixes: int | None
    batting_boundaries_complete: bool | None
    bowling_innings: int | None
    bowling_legal_balls: int | None
    bowling_legal_balls_complete: bool | None
    bowling_runs_conceded: int | None
    bowling_runs_conceded_complete: bool | None
    bowling_wickets: int | None
    bowling_wickets_complete: bool | None
    bowling_unclassified_dismissals: int | None
    bowling_average: float | None
    bowling_economy_rate: float | None
    bowling_strike_rate: float | None
    bowling_maidens: int | None
    bowling_maidens_complete: bool | None
    fielding_innings: int | None
    fielding_dismissals: int | None
    fielding_catches: int | None
    fielding_run_outs: int | None
    fielding_stumpings: int | None


class PlayerStatisticsResponse(BaseModel):
    player_id: str
    scope: StatisticsScope
    format_filter: PlayerFormat | None
    items: list[PlayerStatisticsRecord]
