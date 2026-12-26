import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../lib/apiClient', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../lib/apiClient')>()
  return {
    ...actual,
    get: vi.fn(),
  }
})

import { ApiError, NetworkError, get } from '../lib/apiClient'
import type { OverviewResponse } from '../types/api'
import { getOverview } from './overview'

const mockedGet = vi.mocked(get)

const overviewResponse: OverviewResponse = {
  summary: {
    total_players: 42,
    total_matches: 1200,
    total_runs: 345678,
    total_wickets: 9876,
  },
  format_distribution: [
    { format: 'test', matches: 400 },
    { format: 'odi', matches: 500 },
    { format: 't20i', matches: 300 },
  ],
  top_scorers: [{ player_id: 'p1', name: 'Player One', runs: 15000 }],
  top_wicket_takers: [{ player_id: 'p2', name: null, wickets: 450 }],
  recent_matches: [
    {
      format: 'odi',
      match_id: 'm1',
      dates: ['2024-01-01'],
      team_names: ['Team A', 'Team B'],
      venue: 'Venue',
    },
  ],
  dataset_coverage: {
    mongodb: { matches: 1200, players: 42 },
    parquet: {
      snapshot_id: 'snapshot-1',
      matches_rows: 1200,
      players_rows: 42,
      format_counts: { test: 400, odi: 500, t20i: 300 },
      date_range: { earliest: '2000-01-01', latest: '2024-01-01' },
      formats_available: ['test', 'odi', 't20i'],
    },
    unique_match_count: 1200,
  },
}

beforeEach(() => {
  mockedGet.mockReset()
})

describe('getOverview', () => {
  it('calls GET /overview and parses the response', async () => {
    mockedGet.mockResolvedValue(overviewResponse)

    await expect(getOverview()).resolves.toEqual(overviewResponse)
    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith('/overview')
  })

  it('preserves null totals and nullable coverage', async () => {
    const response: OverviewResponse = {
      ...overviewResponse,
      summary: { ...overviewResponse.summary, total_runs: null, total_wickets: null },
      dataset_coverage: {
        ...overviewResponse.dataset_coverage,
        parquet: null,
        unique_match_count: null,
      },
    }
    mockedGet.mockResolvedValue(response)

    await expect(getOverview()).resolves.toEqual(response)
  })

  it('rejects an invalid overview payload', async () => {
    mockedGet.mockResolvedValue({ summary: {} })

    await expect(getOverview()).rejects.toThrow(/Unexpected response format/)
  })

  it('propagates HTTP API errors', async () => {
    const error = new ApiError(503, 'Overview data unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(getOverview()).rejects.toBe(error)
  })

  it('propagates network errors', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(getOverview()).rejects.toBe(error)
  })
})
