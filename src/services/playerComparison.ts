import { get } from '../lib/apiClient'
import type { PlayerComparisonResponse, PlayerFormat } from '../types/api'

export interface PlayerComparisonQuery {
  playerIds: string[]
  format?: PlayerFormat
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || typeof value === 'number'
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === 'string'
}

function isNullableBoolean(value: unknown): value is boolean | null {
  return value === null || typeof value === 'boolean'
}

function isComparisonResponse(value: unknown): value is PlayerComparisonResponse {
  if (!isRecord(value)) return false
  if (
    typeof value.format !== 'string' ||
    !['all', 'test', 'odi', 't20i'].includes(value.format) ||
    !Array.isArray(value.players)
  ) {
    return false
  }

  return value.players.every((player) => {
    if (
      !isRecord(player) ||
      typeof player.player_id !== 'string' ||
      !isNullableString(player.name)
    ) {
      return false
    }
    const battingValue = player.batting
    const bowlingValue = player.bowling
    const fieldingValue = player.fielding
    const completenessValue = player.completeness
    if (
      !isRecord(battingValue) ||
      !isRecord(bowlingValue) ||
      !isRecord(fieldingValue) ||
      !isRecord(completenessValue)
    ) {
      return false
    }

    const battingFields = [
      'matches',
      'innings',
      'runs',
      'outs',
      'average',
      'balls_faced',
      'strike_rate',
      'highest_score',
      'hundreds',
      'fifties',
      'fours',
      'sixes',
    ]
    const bowlingFields = [
      'matches',
      'innings',
      'balls_bowled',
      'runs_conceded',
      'wickets',
      'average',
      'economy',
      'strike_rate',
    ]
    const fieldingFields = ['catches', 'run_outs', 'stumpings']
    const completenessFields = [
      'batting_runs_complete',
      'batting_balls_faced_complete',
      'batting_boundaries_complete',
      'bowling_legal_balls_complete',
      'bowling_runs_conceded_complete',
      'bowling_wickets_complete',
    ]

    return (
      battingFields.every((field) => isNullableNumber(battingValue[field])) &&
      bowlingFields.every((field) => isNullableNumber(bowlingValue[field])) &&
      fieldingFields.every((field) => isNullableNumber(fieldingValue[field])) &&
      completenessFields.every((field) =>
        isNullableBoolean(completenessValue[field]),
      )
    )
  })
}

function buildPlayerComparisonPath(query: PlayerComparisonQuery): string {
  const params = new URLSearchParams()
  for (const playerId of query.playerIds) {
    params.append('player_ids', playerId)
  }
  params.set('format', query.format ?? 'all')
  return `/players/compare?${params.toString()}`
}

export async function getPlayerComparison(
  query: PlayerComparisonQuery,
): Promise<PlayerComparisonResponse> {
  const response = await get<unknown>(buildPlayerComparisonPath(query))
  if (!isComparisonResponse(response)) {
    throw new Error('Unexpected response format: invalid player comparison payload')
  }
  return response
}
