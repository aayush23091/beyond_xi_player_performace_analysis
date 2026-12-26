import { get } from '../lib/apiClient'
import type {
  MatchFormat,
  PlayerCategory,
  PlayerDirectoryResponse,
  PlayerFormat,
  PlayerResponse,
  PlayerStatisticsResponse,
} from '../types/api'

export interface PlayerDirectoryQuery {
  q?: string
  category?: PlayerCategory
  format?: PlayerFormat
  sort_by?: string
  sort_order?: 'asc' | 'desc'
  limit?: number
  offset?: number
}

export type PlayerStatisticsScope = 'career' | 'yearly' | 'opposition' | 'venue'

export interface PlayerStatisticsQuery {
  scope: PlayerStatisticsScope
  format?: MatchFormat | null
}

const statisticsScopePath: Record<PlayerStatisticsScope, string> = {
  career: '',
  yearly: '/yearly',
  opposition: '/opposition',
  venue: '/venue',
}

function buildPlayerStatisticsPath(
  playerId: string,
  query: PlayerStatisticsQuery,
): string {
  const params = new URLSearchParams()
  if (query.format !== undefined && query.format !== null) {
    params.set('format', query.format)
  }

  const queryString = params.toString()
  return (
    `/players/${encodeURIComponent(playerId)}/statistics` +
    statisticsScopePath[query.scope] +
    (queryString ? `?${queryString}` : '')
  )
}

function buildPlayerDirectoryPath(query: PlayerDirectoryQuery): string {
  const params = new URLSearchParams()
  const search = query.q?.trim()

  if (search) {
    params.set('q', search)
  }
  if (query.category) {
    params.set('category', query.category)
  }
  if (query.format) {
    params.set('format', query.format)
  }
  if (query.sort_by) {
    params.set('sort_by', query.sort_by)
  }
  if (query.sort_order) {
    params.set('sort_order', query.sort_order)
  }
  if (query.limit !== undefined) {
    params.set('limit', String(query.limit))
  }
  if (query.offset !== undefined) {
    params.set('offset', String(query.offset))
  }

  const queryString = params.toString()
  return queryString ? `/players?${queryString}` : '/players'
}

export async function getPlayerDirectory(
  query: PlayerDirectoryQuery = {},
): Promise<PlayerDirectoryResponse> {
  return get<PlayerDirectoryResponse>(buildPlayerDirectoryPath(query))
}

export async function getPlayerDetail(
  playerId: string,
): Promise<PlayerResponse> {
  return get<PlayerResponse>(`/players/${encodeURIComponent(playerId)}`)
}

export async function getPlayerStatistics(
  playerId: string,
  query: PlayerStatisticsQuery,
): Promise<PlayerStatisticsResponse> {
  return get<PlayerStatisticsResponse>(buildPlayerStatisticsPath(playerId, query))
}