export type MatchFormat = 'test' | 'odi' | 't20i'
export type PlayerFormat = 'all' | 'test' | 'odi' | 't20i'
export type StatisticsScope = 'career' | 'format' | 'yearly' | 'opposition' | 'venue'
export type HealthStatus = 'ok' | 'unavailable'
export type ExplanationStatus = 'available' | 'unavailable'

export interface PlayerResponse {
  player_id: string
  source_names: string[]
}

export interface PlayerDirectoryResponse {
  items: PlayerResponse[]
  total_items: number
  limit: number
  offset: number
}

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

export interface HealthResponse {
  status: HealthStatus
}
