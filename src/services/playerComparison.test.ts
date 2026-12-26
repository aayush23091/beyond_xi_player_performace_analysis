import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../lib/apiClient', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../lib/apiClient')>()
  return {
    ...actual,
    get: vi.fn(),
  }
})

import { ApiError, NetworkError, get } from '../lib/apiClient'
import type { PlayerComparisonResponse } from '../types/api'
import { getPlayerComparison } from './playerComparison'

const mockedGet = vi.mocked(get)

const emptyPlayer = {
  player_id: 'p1',
  name: 'Player One',
  batting: {
    matches: 10,
    innings: 10,
    runs: 500,
    outs: 8,
    average: 62.5,
    balls_faced: 600,
    strike_rate: 83.3,
    highest_score: 100,
    hundreds: 1,
    fifties: 2,
    fours: 40,
    sixes: 5,
  },
  bowling: {
    matches: 10,
    innings: 4,
    balls_bowled: 120,
    runs_conceded: 100,
    wickets: 5,
    average: 20,
    economy: 5,
    strike_rate: 24,
  },
  fielding: { catches: 3, run_outs: 1, stumpings: 0 },
  completeness: {
    batting_runs_complete: true,
    batting_balls_faced_complete: true,
    batting_boundaries_complete: true,
    bowling_legal_balls_complete: true,
    bowling_runs_conceded_complete: true,
    bowling_wickets_complete: true,
  },
}

const comparisonResponse: PlayerComparisonResponse = {
  format: 'odi',
  players: [emptyPlayer],
}

beforeEach(() => {
  mockedGet.mockReset()
})

describe('getPlayerComparison', () => {
  it('uses repeated player_ids query parameters and the selected format', async () => {
    mockedGet.mockResolvedValue(comparisonResponse)

    await expect(
      getPlayerComparison({ playerIds: ['ba607b88', '014da3d8'], format: 'odi' }),
    ).resolves.toEqual(comparisonResponse)

    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith(
      '/players/compare?player_ids=ba607b88&player_ids=014da3d8&format=odi',
    )
  })

  it('uses all as the default format', async () => {
    mockedGet.mockResolvedValue(comparisonResponse)

    await getPlayerComparison({ playerIds: ['p1', 'p2'] })

    expect(mockedGet).toHaveBeenCalledWith(
      '/players/compare?player_ids=p1&player_ids=p2&format=all',
    )
  })

  it('preserves null metrics and nullable names', async () => {
    mockedGet.mockResolvedValue({
      ...comparisonResponse,
      players: [
        {
          ...emptyPlayer,
          name: null,
          batting: { ...emptyPlayer.batting, average: null },
          completeness: { ...emptyPlayer.completeness, batting_runs_complete: null },
        },
      ],
    })

    await expect(
      getPlayerComparison({ playerIds: ['p1', 'p2'] }),
    ).resolves.toMatchObject({
      players: [{ name: null, batting: { average: null } }],
    })
  })

  it('rejects an invalid comparison payload', async () => {
    mockedGet.mockResolvedValue({ format: 'odi', players: [{ player_id: 'p1' }] })

    await expect(
      getPlayerComparison({ playerIds: ['p1', 'p2'] }),
    ).rejects.toThrow(/Unexpected response format/)
  })

  it('propagates HTTP 404 and 422 ApiError responses', async () => {
    const notFound = new ApiError(404, 'One or more players not found')
    mockedGet.mockRejectedValueOnce(notFound)
    await expect(
      getPlayerComparison({ playerIds: ['missing', 'p2'] }),
    ).rejects.toBe(notFound)

    const invalid = new ApiError(422, 'Invalid query parameters')
    mockedGet.mockRejectedValueOnce(invalid)
    await expect(
      getPlayerComparison({ playerIds: ['p1', 'p2'] }),
    ).rejects.toBe(invalid)
  })

  it('propagates network errors', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedGet.mockRejectedValue(error)

    await expect(
      getPlayerComparison({ playerIds: ['p1', 'p2'] }),
    ).rejects.toBe(error)
  })
})
