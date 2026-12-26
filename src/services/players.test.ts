import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../lib/apiClient', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../lib/apiClient')>()
  return {
    ...actual,
    get: vi.fn(),
  }
})

import { ApiError, NetworkError } from '../lib/apiClient'
import { get } from '../lib/apiClient'
import {
  getPlayerDirectory,
  getPlayerDetail,
  getPlayerStatistics,
} from './players'

const mockedGet = vi.mocked(get)

const directoryResponse = {
  items: [
    {
      player_id: 'b918fe6d',
      source_names: ['Pawan Kohli'],
    },
  ],
  total_items: 1,
  limit: 10,
  offset: 0,
}

beforeEach(() => {
  mockedGet.mockReset()
})

describe('getPlayerDirectory', () => {
  it('calls /players with the supported q, limit and offset parameters', async () => {
    mockedGet.mockResolvedValue(directoryResponse)

    await expect(
      getPlayerDirectory({ q: 'Kohli', limit: 10, offset: 20 }),
    ).resolves.toEqual(directoryResponse)

    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith('/players?q=Kohli&limit=10&offset=20')
  })

  it('omits q when the search is blank', async () => {
    mockedGet.mockResolvedValue(directoryResponse)

    await getPlayerDirectory({ q: '   ', limit: 10, offset: 0 })

    expect(mockedGet).toHaveBeenCalledWith('/players?limit=10&offset=0')
  })

  it('uses backend defaults when no query parameters are supplied', async () => {
    mockedGet.mockResolvedValue(directoryResponse)

    await getPlayerDirectory()

    expect(mockedGet).toHaveBeenCalledWith('/players')
  })

  it('supports the first page and the maximum backend page size', async () => {
    mockedGet.mockResolvedValue(directoryResponse)

    await getPlayerDirectory({ limit: 100, offset: 0 })

    expect(mockedGet).toHaveBeenCalledWith('/players?limit=100&offset=0')
  })

  it('returns an empty directory as a successful empty response', async () => {
    const emptyResponse = {
      items: [],
      total_items: 0,
      limit: 10,
      offset: 0,
    }
    mockedGet.mockResolvedValue(emptyResponse)

    await expect(getPlayerDirectory({ limit: 10, offset: 0 })).resolves.toEqual(
      emptyResponse,
    )
  })

  it('propagates API errors through the shared error classes', async () => {
    const error = new ApiError(503, 'Player data unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(getPlayerDirectory()).rejects.toBe(error)
  })

  it('propagates network failures without wrapping them', async () => {
    const error = new NetworkError(new Error('Network failure'))
    mockedGet.mockRejectedValue(error)

    await expect(getPlayerDirectory()).rejects.toBe(error)
  })

  it('sends category, format and sort parameters when provided', async () => {
    mockedGet.mockResolvedValue(directoryResponse)

    await getPlayerDirectory({
      category: 'bowling',
      format: 'test',
      sort_by: 'wickets',
      sort_order: 'desc',
      limit: 20,
      offset: 0,
    })

    expect(mockedGet).toHaveBeenCalledWith(
      '/players?category=bowling&format=test&sort_by=wickets&sort_order=desc&limit=20&offset=0',
    )
  })
})

describe('getPlayerDetail', () => {
  beforeEach(() => {
    mockedGet.mockReset()
  })

  it('calls /players/{player_id} and returns the player detail', async () => {
    const detail = { player_id: 'ba607b88', source_names: ['V Kohli'] }
    mockedGet.mockResolvedValue(detail)

    await expect(getPlayerDetail('ba607b88')).resolves.toEqual(detail)
    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith('/players/ba607b88')
  })

  it('encodes the player id in the request path', async () => {
    mockedGet.mockResolvedValue({ player_id: 'a b', source_names: [] })

    await getPlayerDetail('a b')
    expect(mockedGet).toHaveBeenCalledWith('/players/a%20b')
  })

  it('propagates a 404 as an ApiError', async () => {
    const error = new ApiError(404, 'Player not found')
    mockedGet.mockRejectedValue(error)

    await expect(getPlayerDetail('does-not-exist')).rejects.toBe(error)
  })

  it('propagates 503 as an ApiError', async () => {
    const error = new ApiError(503, 'Player data unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(getPlayerDetail('ba607b88')).rejects.toBe(error)
  })

  it('propagates network failures', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(getPlayerDetail('ba607b88')).rejects.toBe(error)
  })
})

describe('getPlayerStatistics', () => {
  beforeEach(() => {
    mockedGet.mockReset()
  })

  const statisticsResponse = {
    player_id: 'ba607b88',
    scope: 'career',
    format_filter: null,
    items: [
      {
        player_id: 'ba607b88',
        format: 'all',
        year: null,
        opposition: null,
        venue_id: null,
        venue: null,
        super_over: false,
        matches: 549,
        batting_runs: 28266,
        batting_average: 52.44,
        batting_strike_rate: 79.66,
      },
    ],
  }

  it('fetches career statistics without a format filter', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'career' }),
    ).resolves.toEqual(statisticsResponse)
    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics',
    )
  })

  it('fetches yearly statistics', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'yearly' }),
    ).resolves.toEqual(statisticsResponse)
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics/yearly',
    )
  })

  it('fetches opposition statistics', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'opposition' }),
    ).resolves.toEqual(statisticsResponse)
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics/opposition',
    )
  })

  it('fetches venue statistics', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'venue' }),
    ).resolves.toEqual(statisticsResponse)
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics/venue',
    )
  })

  it('includes the format query parameter when supplied', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await getPlayerStatistics('ba607b88', {
      scope: 'career',
      format: 'odi',
    })
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics?format=odi',
    )
  })

  it('omits the format query parameter when null', async () => {
    mockedGet.mockResolvedValue(statisticsResponse)

    await getPlayerStatistics('ba607b88', { scope: 'career', format: null })
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/ba607b88/statistics',
    )
  })

  it('returns an empty items list as a successful empty response', async () => {
    const empty = {
      player_id: 'ba607b88',
      scope: 'career',
      format_filter: null,
      items: [],
    }
    mockedGet.mockResolvedValue(empty)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'career' }),
    ).resolves.toEqual(empty)
  })

  it('propagates a 404 for an unknown player', async () => {
    const error = new ApiError(404, 'Player not found')
    mockedGet.mockRejectedValue(error)

    await expect(
      getPlayerStatistics('does-not-exist', { scope: 'career' }),
    ).rejects.toBe(error)
  })

  it('propagates a 503 when statistics are unavailable', async () => {
    const error = new ApiError(503, 'Player statistics unavailable')
    mockedGet.mockRejectedValue(error)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'career' }),
    ).rejects.toBe(error)
  })

  it('propagates network failures', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(
      getPlayerStatistics('ba607b88', { scope: 'career' }),
    ).rejects.toBe(error)
  })
})