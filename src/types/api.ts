export type MatchFormat = 'test' | 'odi' | 't20i'
export type PlayerFormat = 'all' | 'test' | 'odi' | 't20i'
export type StatisticsScope = 'career' | 'format' | 'yearly' | 'opposition' | 'venue'
export type HealthStatus = 'ok' | 'unavailable'
export type ExplanationStatus = 'available' | 'unavailable'

export interface PlayerResponse {
  player_id: string
  source_names: string[]
  country?: string | null
  date_of_birth?: string | null
  playing_role?: string | null
  batting_style?: string | null
  bowling_style?: string | null
  profile_source?: string | null
  profile_source_id?: string | null
  profile_verified_at?: string | null
  photo_url?: string | null
  photo_source?: string | null
  photo_source_url?: string | null
  photo_license?: string | null
  photo_license_url?: string | null
  photo_attribution?: string | null
  photo_description?: string | null
  photo_verified_at?: string | null
}

export interface PlayerRankingStatistics {
  metric: string | null
  value: number | null
}

export interface PlayerDirectoryItem extends PlayerResponse {
  rank?: number | null
  ranking?: PlayerRankingStatistics | null
}

export interface PlayerDirectoryResponse {
  items: PlayerDirectoryItem[]
  total_items: number
  limit: number
  offset: number
  category?: PlayerCategory
  format?: PlayerFormat
  sort_by?: string
  sort_order?: 'asc' | 'desc'
}

export type PlayerCategory = 'batting' | 'bowling'

export interface MatchResponse {
  format: MatchFormat
  match_id: string
  match_type: string | null
  data_version: string | null
  revision: number | null
  source_filename: string
  created: string | null
  dates: string[] | null
  team_names: string[]
  gender: string | null
  venue: string | null
  venue_id: string | null
  city: string | null
  balls_per_over: number | null
  overs: number | null
  match_type_number: number | null
  innings_count: number | null
  missing_annotations_json: string | null
}

export interface MatchListResponse {
  items: MatchResponse[]
  total_items: number
  limit: number
  offset: number
}

export interface PlayerStatisticsRecord {
  player_id: string
  format: PlayerFormat
  year: number | null
  opposition: string | null
  venue_id: string | null
  venue: string | null
  super_over: boolean
  matches: number | null
  batting_innings: number | null
  batting_runs: number | null
  batting_runs_complete: boolean | null
  batting_balls_faced: number | null
  batting_balls_faced_complete: boolean | null
  batting_outs: number | null
  batting_not_outs: number | null
  batting_average: number | null
  batting_strike_rate: number | null
  batting_highest_score: number | null
  batting_fifties: number | null
  batting_hundreds: number | null
  batting_ducks: number | null
  batting_fours: number | null
  batting_sixes: number | null
  batting_boundaries_complete: boolean | null
  bowling_innings: number | null
  bowling_legal_balls: number | null
  bowling_legal_balls_complete: boolean | null
  bowling_runs_conceded: number | null
  bowling_runs_conceded_complete: boolean | null
  bowling_wickets: number | null
  bowling_wickets_complete: boolean | null
  bowling_unclassified_dismissals: number | null
  bowling_average: number | null
  bowling_economy_rate: number | null
  bowling_strike_rate: number | null
  bowling_maidens: number | null
  bowling_maidens_complete: boolean | null
  fielding_innings: number | null
  fielding_dismissals: number | null
  fielding_catches: number | null
  fielding_run_outs: number | null
  fielding_stumpings: number | null
}

export interface PlayerStatisticsResponse {
  player_id: string
  scope: StatisticsScope
  format_filter: PlayerFormat | null
  items: PlayerStatisticsRecord[]
}

export interface PredictionRequest {
  player_id: string
  format: MatchFormat
  match_start_date: string
  innings_number: number
  opposition_team_id: string | null
  venue_id: string | null
  venue_name: string | null
}

export interface ModelProvenance {
  model_type: string
  model_version: string
  artifact_sha256: string
  feature_schema_version: string
}

export interface FeatureProvenance {
  source_revision: number
  history_cutoff_exclusive: string
  prior_format_innings: number
}

export interface SHAPContribution {
  feature: string
  feature_value: number
  shap_value: number
}

export interface SHAPExplanation {
  method: string
  output_scale: string
  expected_value: number
  additivity_residual: number
  contributions: SHAPContribution[]
}

export interface PredictionResponse {
  prediction_id: string
  player_id: string
  format: MatchFormat
  predicted_runs: number
  generated_at: string
  model: ModelProvenance
  feature_provenance: FeatureProvenance
  explanation_status: ExplanationStatus
  explanation_error_code: string | null
  explanation: SHAPExplanation | null
}

export interface OverviewSummary {
  total_players: number
  total_matches: number
  total_runs: number | null
  total_wickets: number | null
}

export interface OverviewFormatDistributionEntry {
  format: MatchFormat
  matches: number
}

export interface OverviewTopScorer {
  player_id: string
  name: string | null
  runs: number
}

export interface OverviewTopWicketTaker {
  player_id: string
  name: string | null
  wickets: number
}

export interface OverviewRecentMatch {
  format: MatchFormat
  match_id: string
  dates: string[] | null
  team_names: string[]
  venue: string | null
}

export interface OverviewMongoDBCoverage {
  matches: number
  players: number
}

export interface OverviewParquetCoverage {
  snapshot_id: string | null
  matches_rows: number | null
  players_rows: number | null
  format_counts: Record<string, number>
  date_range: Record<string, string | null>
  formats_available: string[]
}

export interface OverviewDatasetCoverage {
  mongodb: OverviewMongoDBCoverage
  parquet: OverviewParquetCoverage | null
  unique_match_count: number | null
}

export interface OverviewResponse {
  summary: OverviewSummary
  format_distribution: OverviewFormatDistributionEntry[]
  top_scorers: OverviewTopScorer[]
  top_wicket_takers: OverviewTopWicketTaker[]
  recent_matches: OverviewRecentMatch[]
  dataset_coverage: OverviewDatasetCoverage
}

export interface ComparisonBatting {
  matches: number | null
  innings: number | null
  runs: number | null
  outs: number | null
  average: number | null
  balls_faced: number | null
  strike_rate: number | null
  highest_score: number | null
  hundreds: number | null
  fifties: number | null
  fours: number | null
  sixes: number | null
}

export interface ComparisonBowling {
  matches: number | null
  innings: number | null
  balls_bowled: number | null
  runs_conceded: number | null
  wickets: number | null
  average: number | null
  economy: number | null
  strike_rate: number | null
}

export interface ComparisonFielding {
  catches: number | null
  run_outs: number | null
  stumpings: number | null
}

export interface ComparisonCompleteness {
  batting_runs_complete: boolean | null
  batting_balls_faced_complete: boolean | null
  batting_boundaries_complete: boolean | null
  bowling_legal_balls_complete: boolean | null
  bowling_runs_conceded_complete: boolean | null
  bowling_wickets_complete: boolean | null
}

export interface PlayerComparisonEntry {
  player_id: string
  name: string | null
  batting: ComparisonBatting
  bowling: ComparisonBowling
  fielding: ComparisonFielding
  completeness: ComparisonCompleteness
}

export interface PlayerComparisonResponse {
  format: PlayerFormat
  players: PlayerComparisonEntry[]
}

export type AnalyticsFormat = 'all' | 'test' | 'odi' | 't20i'

export interface HistoricalFilters {
  format: AnalyticsFormat
  start_year: number | null
  end_year: number | null
}

export interface HistoricalCoverage {
  coverage_start_year: number | null
  coverage_end_year: number | null
  first_year: number | null
  last_year: number | null
  as_of: string
  coverage_end_partial: boolean
  partial_years: number[]
}

export interface HistoricalTrendPoint {
  year: number
  format: string
  matches: number
  runs: number | null
  wickets: number | null
  batting_average: number | null
  batting_strike_rate: number | null
  bowling_average: number | null
  bowling_economy_rate: number | null
  bowling_strike_rate: number | null
  partial: boolean
}

export interface HistoricalTrendsResponse {
  filters: HistoricalFilters
  coverage: HistoricalCoverage
  points: HistoricalTrendPoint[]
}

export interface DismissalItem {
  kind: string
  count: number
  share: number | null
  bowler_credited: boolean | null
}

export interface DismissalAnalyticsResponse {
  filters: HistoricalFilters
  items: DismissalItem[]
  total_dismissals: number
  coverage: HistoricalCoverage
}

export interface HealthResponse {
  status: HealthStatus
}

export type UserRole = 'user' | 'admin'

export interface UserResponse {
  id: string
  full_name: string
  email: string
  role: UserRole
  created_at: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  full_name: string
  email: string
  password: string
  confirm_password: string
}

export interface UpdateProfileRequest {
  full_name: string
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
  confirm_password: string
}
