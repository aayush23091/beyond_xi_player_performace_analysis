from __future__ import annotations

from pydantic import BaseModel

from app.schemas.player_statistics import StatisticFormat


class ComparisonBatting(BaseModel):
    """Batting metrics copied verbatim from the stored statistics record.

    The metrics are the derived-statistics fields for the requested
    record:

    - ``matches``: distinct matches with an observed role in the group.
    - ``innings``: ``batting_innings`` (innings as striker/non-striker or
      identified as dismissed).
    - ``runs``: ``batting_runs`` (sum of batter runs).
    - ``outs``: ``batting_outs`` (innings with an identified dismissal).
    - ``average``: stored ``batting_average`` (``runs / outs``); null when
      there are no outs or the run total is incomplete.
    - ``balls_faced``: ``batting_balls_faced`` (deliveries faced without
      wides).
    - ``strike_rate``: stored ``batting_strike_rate``
      (``100 * runs / balls_faced``); null for zero balls or incomplete
      values.
    - ``highest_score``: ``batting_highest_score``.
    - ``hundreds`` / ``fifties``: innings with 100+ / 50-99 runs.
    - ``fours`` / ``sixes``: recorded boundary counts.

    Nulls are preserved from the source record; they are never replaced with
    zero.
    """

    matches: int | None = None
    innings: int | None = None
    runs: int | None = None
    outs: int | None = None
    average: float | None = None
    balls_faced: int | None = None
    strike_rate: float | None = None
    highest_score: int | None = None
    hundreds: int | None = None
    fifties: int | None = None
    fours: int | None = None
    sixes: int | None = None


class ComparisonBowling(BaseModel):
    """Bowling metrics copied verbatim from the stored statistics record.

    - ``matches``: distinct matches with an observed role in the group.
    - ``innings``: ``bowling_innings``.
    - ``balls_bowled``: ``bowling_legal_balls`` (legal deliveries only).
    - ``runs_conceded``: ``bowling_runs_conceded``.
    - ``wickets``: ``bowling_wickets`` (bowler-credited dismissals).
    - ``average``: stored ``bowling_average`` (``runs_conceded / wickets``);
      null when there are no credited wickets or values are incomplete.
    - ``economy``: stored ``bowling_economy_rate``
      (``6 * runs_conceded / legal_balls``); null for zero legal balls or
      incomplete values.
    - ``strike_rate``: stored ``bowling_strike_rate``
      (``legal_balls / wickets``); null when there are no credited wickets.

    Best bowling figures and five-wicket hauls are not stored in the
    derived-statistics schema and are therefore not exposed, rather than
    calculated from incomplete data.
    """

    matches: int | None = None
    innings: int | None = None
    balls_bowled: int | None = None
    runs_conceded: int | None = None
    wickets: int | None = None
    average: float | None = None
    economy: float | None = None
    strike_rate: float | None = None


class ComparisonFielding(BaseModel):
    """Fielding counts copied verbatim from the stored statistics record.

    - ``catches``: ``fielding_catches`` (``caught`` and ``caught and
      bowled`` attributed to the player).
    - ``run_outs``: ``fielding_run_outs``.
    - ``stumpings``: ``fielding_stumpings``.
    """

    catches: int | None = None
    run_outs: int | None = None
    stumpings: int | None = None


class ComparisonCompleteness(BaseModel):
    """Whether the source totals for the shown metrics were complete.

    These mirrored flags let a consumer distinguish a genuine zero from a
    value that could not be derived. ``None`` means the flag was absent (for
    example when no statistics record exists for the player).
    """

    batting_runs_complete: bool | None = None
    batting_balls_faced_complete: bool | None = None
    batting_boundaries_complete: bool | None = None
    bowling_legal_balls_complete: bool | None = None
    bowling_runs_conceded_complete: bool | None = None
    bowling_wickets_complete: bool | None = None


class PlayerComparisonEntry(BaseModel):
    player_id: str
    name: str | None
    batting: ComparisonBatting
    bowling: ComparisonBowling
    fielding: ComparisonFielding
    completeness: ComparisonCompleteness


class PlayerComparisonResponse(BaseModel):
    format: StatisticFormat
    players: list[PlayerComparisonEntry]
