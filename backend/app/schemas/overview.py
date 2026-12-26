from __future__ import annotations

from pydantic import BaseModel

from app.schemas.matches import MatchFormat


class SummaryMetrics(BaseModel):
    total_players: int
    total_matches: int
    total_runs: int | None
    total_wickets: int | None


class FormatDistributionEntry(BaseModel):
    format: MatchFormat
    matches: int


class TopScorer(BaseModel):
    player_id: str
    name: str | None
    runs: int


class TopWicketTaker(BaseModel):
    player_id: str
    name: str | None
    wickets: int


class RecentMatch(BaseModel):
    format: MatchFormat
    match_id: str
    dates: list[str] | None
    team_names: list[str]
    venue: str | None


class MongoDBCoverage(BaseModel):
    matches: int
    players: int


class ParquetCoverage(BaseModel):
    snapshot_id: str | None
    matches_rows: int | None
    players_rows: int | None
    format_counts: dict[str, int]
    date_range: dict[str, str | None]
    formats_available: list[str]


class DatasetCoverage(BaseModel):
    mongodb: MongoDBCoverage
    parquet: ParquetCoverage | None
    unique_match_count: int | None


class OverviewResponse(BaseModel):
    summary: SummaryMetrics
    format_distribution: list[FormatDistributionEntry]
    top_scorers: list[TopScorer]
    top_wicket_takers: list[TopWicketTaker]
    recent_matches: list[RecentMatch]
    dataset_coverage: DatasetCoverage
