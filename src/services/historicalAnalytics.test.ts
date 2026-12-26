import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../lib/apiClient', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../lib/apiClient')>()
  return {
    ...actual,
    get: vi.fn(),
  }
})

import { ApiError, NetworkError, get } from '../lib/apiClient'
import type {
  DismissalAnalyticsResponse,
  HistoricalTrendsResponse,
} from '../types/api'
import {
  getDismissalAnalytics,
  getHistoricalTrends,
} from './historicalAnalytics'

const mockedGet = vi.mocked(get)

const coverage = {
  coverage_start_year: 2001,
  coverage_end_year: 2026,
  first_year: 2024,
  last_year: 2026,
  as_of: '2026-12-02',
  coverage_end_partial: true,
  partial_years: [2026],
}

const filters = { format: 'all' as const, start_year: null, end_year: null }

const trendsResponse: HistoricalTrendsResponse = {
  filters,
  coverage,
  points: [
    {
      year: 2024,
      format: 'all',
      matches: 120,
      runs: 45000,
      wickets: 3200,
      batting_average: 31.2,
      batting_strike_rate: 72.4,
      bowling_average: 28.9,
      bowling_economy_rate: 5.12,
      bowling_strike_rate: 33.8,
      partial: false,
    },
    {
      year: 2026,
      format: 'all',
      matches: 40,
      runs: 12000,
      wickets: null,
      batting_average: null,
      batting_strike_rate: 70.1,
      bowling_average: null,
      bowling_economy_rate: null,
      bowling_strike_rate: null,
      partial: true,
    },
  ],
}

const allKinds = [
  'bowled',
  'caught',
  'caught and bowled',
  'lbw',
  'stumped',
  'hit wicket',
  'run out',
  'retired hurt',
  'retired out',
  'retired not out',
  'obstructing the field',
  'hit the ball twice',
  'handled the ball',
  'timed out',
]

const dismissalResponse: DismissalAnalyticsResponse = {
  filters,
  coverage,
  total_dismissals: 100,
  items: allKinds.map((kind, index) => ({
    kind,
    count: index === 0 ? 60 : index === 1 ? 40 : 0,
    share: index === 0 ? 0.6 : index === 1 ? 0.4 : 0,
    bowler_credited: ['bowled', 'caught'].includes(kind) ? true : false,
  })),
}

beforeEach(() => {
  mockedGet.mockReset()
})

describe('getHistoricalTrends', () => {
  it('calls GET /analytics/historical without query parameters by default', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    await expect(getHistoricalTrends()).resolves.toEqual(trendsResponse)
    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith('/analytics/historical')
  })

  it('serializes the format query parameter', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    await getHistoricalTrends({ format: 'odi' })

    expect(mockedGet).toHaveBeenCalledWith('/analytics/historical?format=odi')
  })

  it('supports all format selector values', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    for (const format of ['all', 'test', 'odi', 't20i'] as const) {
      await getHistoricalTrends({ format })
    }

    expect(mockedGet).toHaveBeenNthCalledWith(1, '/analytics/historical?format=all')
    expect(mockedGet).toHaveBeenNthCalledWith(2, '/analytics/historical?format=test')
    expect(mockedGet).toHaveBeenNthCalledWith(3, '/analytics/historical?format=odi')
    expect(mockedGet).toHaveBeenNthCalledWith(4, '/analytics/historical?format=t20i')
  })

  it('serializes optional start_year and end_year filters', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    await getHistoricalTrends({ format: 'test', start_year: 2010, end_year: 2020 })

    expect(mockedGet).toHaveBeenCalledWith(
      '/analytics/historical?format=test&start_year=2010&end_year=2020',
    )
  })

  it('supports a single bound year filter', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    await getHistoricalTrends({ start_year: 2015 })
    await getHistoricalTrends({ end_year: 2026 })

    expect(mockedGet).toHaveBeenNthCalledWith(
      1,
      '/analytics/historical?start_year=2015',
    )
    expect(mockedGet).toHaveBeenNthCalledWith(2, '/analytics/historical?end_year=2026')
  })

  it('omits undefined, null and non-integer year parameters', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    await getHistoricalTrends({
      format: 't20i',
      start_year: undefined,
      end_year: null,
    })
    expect(mockedGet).toHaveBeenLastCalledWith('/analytics/historical?format=t20i')

    await getHistoricalTrends({
      format: 't20i',
      start_year: 2015.5,
    })
    expect(mockedGet).toHaveBeenLastCalledWith('/analytics/historical?format=t20i')
  })

  it('parses nullable metric values without coercing them to zero', async () => {
    mockedGet.mockResolvedValue(trendsResponse)

    const response = await getHistoricalTrends({ format: 'all' })

    expect(response.points[1].wickets).toBeNull()
    expect(response.points[1].batting_average).toBeNull()
    expect(response.points[1].bowling_economy_rate).toBeNull()
    expect(response.points[1].matches).toBe(40)
    expect(response.coverage.partial_years).toEqual([2026])
    expect(response.coverage.coverage_end_partial).toBe(true)
  })

  it('returns an empty points list as a successful empty response', async () => {
    const empty: HistoricalTrendsResponse = {
      filters: { format: 'odi', start_year: 1990, end_year: 1995 },
      coverage: { ...coverage, first_year: null, last_year: null },
      points: [],
    }
    mockedGet.mockResolvedValue(empty)

    await expect(getHistoricalTrends({ format: 'odi' })).resolves.toEqual(empty)
  })

  it('rejects an invalid historical trends payload', async () => {
    mockedGet.mockResolvedValue({ filters, coverage, points: [{ year: 'bad' }] })

    await expect(getHistoricalTrends()).rejects.toThrow(/Unexpected response format/)
  })

  it('propagates HTTP API errors', async () => {
    const error = new ApiError(503, 'Historical analytics data unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(getHistoricalTrends()).rejects.toBe(error)
  })

  it('propagates 422 validation errors', async () => {
    const error = new ApiError(422, 'start_year must be on or before end_year')
    mockedGet.mockRejectedValue(error)

    await expect(getHistoricalTrends()).rejects.toBe(error)
  })

  it('propagates network failures', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(getHistoricalTrends()).rejects.toBe(error)
  })
})

describe('getDismissalAnalytics', () => {
  it('calls GET /analytics/historical/dismissals with the format filter', async () => {
    mockedGet.mockResolvedValue(dismissalResponse)

    await expect(getDismissalAnalytics({ format: 'test' })).resolves.toEqual(
      dismissalResponse,
    )
    expect(mockedGet).toHaveBeenCalledWith(
      '/analytics/historical/dismissals?format=test',
    )
  })

  it('calls the dismissals endpoint without query parameters by default', async () => {
    mockedGet.mockResolvedValue(dismissalResponse)

    await getDismissalAnalytics()

    expect(mockedGet).toHaveBeenCalledWith('/analytics/historical/dismissals')
  })

  it('serializes optional start_year and end_year filters', async () => {
    mockedGet.mockResolvedValue(dismissalResponse)

    await getDismissalAnalytics({ format: 'odi', start_year: 2001, end_year: 2026 })

    expect(mockedGet).toHaveBeenCalledWith(
      '/analytics/historical/dismissals?format=odi&start_year=2001&end_year=2026',
    )
  })

  it('omits invalid year parameters', async () => {
    mockedGet.mockResolvedValue(dismissalResponse)

    await getDismissalAnalytics({ format: 't20i', start_year: null, end_year: undefined })

    expect(mockedGet).toHaveBeenCalledWith(
      '/analytics/historical/dismissals?format=t20i',
    )
  })

  it('preserves all 14 dismissal kinds and their shares verbatim', async () => {
    mockedGet.mockResolvedValue(dismissalResponse)

    const response = await getDismissalAnalytics({ format: 'all' })

    expect(response.items).toHaveLength(14)
    expect(response.items.map((item) => item.kind)).toEqual(allKinds)
    expect(response.total_dismissals).toBe(100)
    expect(response.items[0].count).toBe(60)
    expect(response.items[0].share).toBeCloseTo(0.6)
  })

  it('preserves null shares for zero-dismissal responses', async () => {
    const emptyResponse: DismissalAnalyticsResponse = {
      filters,
      coverage: { ...coverage, first_year: null, last_year: null },
      total_dismissals: 0,
      items: allKinds.map((kind) => ({
        kind,
        count: 0,
        share: null,
        bowler_credited: null,
      })),
    }
    mockedGet.mockResolvedValue(emptyResponse)

    await expect(getDismissalAnalytics()).resolves.toEqual(emptyResponse)
  })

  it('rejects an invalid dismissal payload', async () => {
    mockedGet.mockResolvedValue({ filters, coverage, items: [], total_dismissals: 'x' })

    await expect(getDismissalAnalytics()).rejects.toThrow(/Unexpected response format/)
  })

  it('propagates HTTP API errors', async () => {
    const error = new ApiError(503, 'Historical analytics data unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(getDismissalAnalytics()).rejects.toBe(error)
  })

  it('propagates network failures', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(getDismissalAnalytics()).rejects.toBe(error)
  })
})
