import { get } from '../lib/apiClient'
import type { OverviewResponse } from '../types/api'

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || typeof value === 'number'
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === 'string'
}

function isNullableStringArray(value: unknown): value is string[] | null {
  return (
    value === null ||
    (Array.isArray(value) && value.every((item) => typeof item === 'string'))
  )
}

function isOverviewResponse(value: unknown): value is OverviewResponse {
  if (!isRecord(value)) return false

  const summary = value.summary
  if (
    !isRecord(summary) ||
    typeof summary.total_players !== 'number' ||
    typeof summary.total_matches !== 'number' ||
    !isNullableNumber(summary.total_runs) ||
    !isNullableNumber(summary.total_wickets)
  ) {
    return false
  }

  const formatDistribution = value.format_distribution
  if (
    !Array.isArray(formatDistribution) ||
    !formatDistribution.every(
      (entry) =>
        isRecord(entry) &&
        typeof entry.format === 'string' &&
        ['test', 'odi', 't20i'].includes(entry.format) &&
        typeof entry.matches === 'number',
    )
  ) {
    return false
  }

  const topScorers = value.top_scorers
  if (
    !Array.isArray(topScorers) ||
    !topScorers.every(
      (entry) =>
        isRecord(entry) &&
        typeof entry.player_id === 'string' &&
        isNullableString(entry.name) &&
        typeof entry.runs === 'number',
    )
  ) {
    return false
  }

  const topWicketTakers = value.top_wicket_takers
  if (
    !Array.isArray(topWicketTakers) ||
    !topWicketTakers.every(
      (entry) =>
        isRecord(entry) &&
        typeof entry.player_id === 'string' &&
        isNullableString(entry.name) &&
        typeof entry.wickets === 'number',
    )
  ) {
    return false
  }

  const recentMatches = value.recent_matches
  if (
    !Array.isArray(recentMatches) ||
    !recentMatches.every(
      (entry) =>
        isRecord(entry) &&
        typeof entry.format === 'string' &&
        ['test', 'odi', 't20i'].includes(entry.format) &&
        typeof entry.match_id === 'string' &&
        isNullableStringArray(entry.dates) &&
        Array.isArray(entry.team_names) &&
        entry.team_names.every((team) => typeof team === 'string') &&
        isNullableString(entry.venue),
    )
  ) {
    return false
  }

  const coverage = value.dataset_coverage
  if (!isRecord(coverage) || !isRecord(coverage.mongodb)) return false
  if (
    typeof coverage.mongodb.matches !== 'number' ||
    typeof coverage.mongodb.players !== 'number' ||
    !isNullableNumber(coverage.unique_match_count)
  ) {
    return false
  }

  if (coverage.parquet !== null) {
    const parquet = coverage.parquet
    if (
      !isRecord(parquet) ||
      !isNullableString(parquet.snapshot_id) ||
      !isNullableNumber(parquet.matches_rows) ||
      !isNullableNumber(parquet.players_rows) ||
      !isRecord(parquet.format_counts) ||
      !Object.values(parquet.format_counts).every(
        (count) => typeof count === 'number',
      ) ||
      !isRecord(parquet.date_range) ||
      !Object.values(parquet.date_range).every(
        (date) => date === null || typeof date === 'string',
      ) ||
      !Array.isArray(parquet.formats_available) ||
      !parquet.formats_available.every((format) => typeof format === 'string')
    ) {
      return false
    }
  }

  return true
}

export async function getOverview(): Promise<OverviewResponse> {
  const response = await get<unknown>('/overview')
  if (!isOverviewResponse(response)) {
    throw new Error('Unexpected response format: invalid overview payload')
  }
  return response
}
