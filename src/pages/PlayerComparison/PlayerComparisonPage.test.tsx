import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import { getOverview } from '../../services/overview'
import { getPlayerComparison } from '../../services/playerComparison'
import { getPlayerDetail, getPlayerDirectory } from '../../services/players'
import type {
  OverviewResponse,
  PlayerComparisonResponse,
  PlayerDirectoryResponse,
} from '../../types/api'
import { PLAYER_COMPARISON_PALETTE } from './playerColors'
import PlayerComparisonPage from './PlayerComparisonPage'

vi.mock('../../services/playerComparison', () => ({
  getPlayerComparison: vi.fn(),
}))
vi.mock('../../services/players', () => ({
  getPlayerDirectory: vi.fn(),
  getPlayerDetail: vi.fn(),
}))
vi.mock('../../services/overview', () => ({
  getOverview: vi.fn(),
}))

const mockedGetPlayerDirectory = vi.mocked(getPlayerDirectory)
const mockedGetPlayerDetail = vi.mocked(getPlayerDetail)
const mockedGetPlayerComparison = vi.mocked(getPlayerComparison)
const mockedGetOverview = vi.mocked(getOverview)

const directory: PlayerDirectoryResponse = {
  items: [
    { player_id: 'p1', source_names: ['Player One'] },
    { player_id: 'p2', source_names: ['Player Two'] },
    { player_id: 'p3', source_names: ['Player Three'] },
    { player_id: 'p4', source_names: ['Player Four'] },
    { player_id: 'p5', source_names: ['Player Five'] },
  ],
  total_items: 5,
  limit: 100,
  offset: 0,
}

const overview: OverviewResponse = {
  summary: { total_players: 6349, total_matches: 1000, total_runs: 100, total_wickets: 50 },
  format_distribution: [{ format: 'test', matches: 100 }],
  top_scorers: [
    { player_id: 'ba607b88', name: 'V Kohli', runs: 28266 },
    { player_id: 'a343262c', name: 'JE Root', runs: 23012 },
  ],
  top_wicket_takers: [
    { player_id: 'd12143bf', name: 'JM Anderson', wickets: 950 },
    { player_id: 'eba6a852', name: 'SCJ Broad', wickets: 840 },
  ],
  recent_matches: [],
  dataset_coverage: {
    mongodb: { matches: 1000, players: 6349 },
    parquet: null,
    unique_match_count: 1000,
  },
}

function entry(
  player_id: string,
  name: string | null,
  overrides: Partial<PlayerComparisonResponse['players'][number]> = {},
): PlayerComparisonResponse['players'][number] {
  return {
    player_id,
    name,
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
    ...overrides,
  }
}

function comparison(
  ids: string[],
  format: PlayerComparisonResponse['format'] = 'all',
): PlayerComparisonResponse {
  return {
    format,
    players: ids.map((id) => entry(id, id.toUpperCase())),
  }
}

function directoryPage(
  items: { player_id: string; source_names: string[] }[],
  offset = 0,
  totalItems = items.length,
): PlayerDirectoryResponse {
  return { items, total_items: totalItems, limit: 20, offset }
}

beforeEach(() => {
  mockedGetPlayerDirectory.mockReset()
  mockedGetPlayerDetail.mockReset()
  mockedGetPlayerComparison.mockReset()
  mockedGetOverview.mockReset()

  // Initial default fetch (limit=2) resolves the first two directory entries.
  mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
    if (!query.q && (query.limit ?? 20) <= 2) {
      return {
        items: directory.items.slice(0, 2),
        total_items: directory.total_items,
        limit: query.limit ?? 20,
        offset: query.offset ?? 0,
      }
    }
    return directory
  })
  mockedGetPlayerComparison.mockImplementation(async ({ playerIds, format }) =>
    comparison(playerIds, format ?? 'all'),
  )
  mockedGetOverview.mockResolvedValue(overview)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('PlayerComparisonPage', () => {
  it('loads real player options and selects the first two players automatically', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} />)

    expect(screen.getByText(/loading player directory/i)).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))
    expect(mockedGetPlayerComparison).toHaveBeenCalledWith({
      playerIds: ['p1', 'p2'],
      format: 'all',
    })
    expect(screen.getByRole('button', { name: /Player A: Player One/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Player B: Player Two/i })).toBeInTheDocument()
  })

  it('renders API statistics and preserves null versus zero', async () => {
    mockedGetPlayerComparison.mockResolvedValue({
      format: 'all',
      players: [
        entry('p1', 'Player One', {
          batting: { ...entry('p1', null).batting, runs: 0, average: null },
        }),
        entry('p2', 'Player Two'),
      ],
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)

    const table = await screen.findByRole('table')
    await waitFor(() =>
      expect(within(table).getByRole('columnheader', { name: 'Player One' })).toBeInTheDocument(),
    )
    expect(within(table).getAllByText('0').length).toBeGreaterThan(0)
    expect(within(table).getAllByText('—').length).toBeGreaterThan(0)
  })

  it('prevents duplicate players and enforces the five-player maximum', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    // Server-side search for Player A excludes already-selected Player Two.
    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({
        q: undefined,
        limit: 20,
        offset: 0,
      }),
    )
    const listbox = await screen.findByRole('listbox', { name: /Player A players/i })
    await waitFor(() => expect(within(listbox).getAllByRole('option').length).toBeGreaterThan(0))
    const optionNames = within(listbox)
      .getAllByRole('option')
      .map((option) => option.textContent ?? '')
    expect(optionNames).toContain('Player Onep1')
    // Player Two is already selected as Player B, so its option is excluded.
    expect(optionNames).not.toContain('Player Twop2')

    // Add remaining players via recommendations to reach five.
    fireEvent.click(await screen.findByRole('button', { name: /Add V Kohli to comparison/i }))
    fireEvent.click(await screen.findByRole('button', { name: /Add JE Root to comparison/i }))
    fireEvent.click(await screen.findByRole('button', { name: /Add JM Anderson to comparison/i }))

    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['p1', 'p2', 'ba607b88', 'a343262c', 'd12143bf'],
        format: 'all',
      }),
    )
    await waitFor(() =>
      expect(screen.getAllByText(/Maximum of five players reached/i).length).toBeGreaterThan(0),
    )
  })

  it('switches format and requests the selected API format', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: 'Test' }))
    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['p1', 'p2'],
        format: 'test',
      }),
    )
  })

  it('shows loading and clears stale results while a new selection is pending', async () => {
    let resolveNext!: (response: PlayerComparisonResponse) => void
    mockedGetPlayerComparison
      .mockResolvedValueOnce(comparison(['p1', 'p2']))
      .mockReturnValueOnce(new Promise((resolve) => { resolveNext = resolve }))

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('Player One').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const listbox = await screen.findByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /Player Three/i })).toBeInTheDocument(),
    )
    fireEvent.click(within(listbox).getByRole('option', { name: /Player Three/i }))

    expect(screen.getByText(/loading comparison/i)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Player One' })).not.toBeInTheDocument()

    resolveNext(comparison(['p3', 'p2']))
    await waitFor(() => expect(screen.getAllByText('Player Three').length).toBeGreaterThan(0))
  })

  it('handles HTTP 404 and 422 comparison errors with retry', async () => {
    mockedGetPlayerComparison
      .mockRejectedValueOnce(new ApiError(404, 'One or more players not found'))
      .mockResolvedValueOnce(comparison(['p1', 'p2']))

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not load comparison/i)
    expect(alert).toHaveTextContent(/could not be found/i)
    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    mockedGetPlayerComparison.mockRejectedValueOnce(
      new ApiError(422, 'Invalid query parameters'),
    )
    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/rejected/i)
  })

  it('shows a directory error and retries without using hardcoded players', async () => {
    mockedGetPlayerDirectory
      .mockRejectedValueOnce(new NetworkError(new Error('connect ECONNREFUSED')))
      .mockResolvedValueOnce({
        items: directory.items.slice(0, 2),
        total_items: directory.total_items,
        limit: 2,
        offset: 0,
      })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not load eligible players/i)
    expect(screen.queryByText('Player One')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))

    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))
  })
})

describe('PlayerComparisonPage server-side search', () => {
  it('searches by full name using the real directory API', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Virat Kohli') {
        return directoryPage([{ player_id: 'ba607b88', source_names: ['V Kohli'] }])
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })
    fireEvent.change(input, { target: { value: 'Virat Kohli' } })

    await waitFor(
      () => expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({
        q: 'Virat Kohli',
        limit: 20,
        offset: 0,
      }),
      { timeout: 2000 },
    )
    const listbox = await screen.findByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /V Kohli/i })).toBeInTheDocument(),
    )
  })

  it('supports partial name search', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Koh') {
        return directoryPage([
          { player_id: 'ba607b88', source_names: ['V Kohli'] },
          { player_id: 'b918fe6d', source_names: ['Pawan Kohli'] },
        ])
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player B: Player Two/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player b players/i })
    fireEvent.change(input, { target: { value: 'Koh' } })

    const listbox = await screen.findByRole('listbox', { name: /Player B players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /V Kohli/i })).toBeInTheDocument(),
    )
    expect(within(listbox).getByRole('option', { name: /Pawan Kohli/i })).toBeInTheDocument()
  })

  it('finds a player outside the first 100 directory entries and selects the canonical id', async () => {
    const outsideFirstHundred = { player_id: '3fb19989', source_names: ['MA Starc'] }
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Starc') {
        return directoryPage([outsideFirstHundred], 0, 1)
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, 6349)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })
    fireEvent.change(input, { target: { value: 'Starc' } })

    const listbox = await screen.findByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /MA Starc/i })).toBeInTheDocument(),
    )
    fireEvent.click(within(listbox).getByRole('option', { name: /MA Starc/i }))

    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['3fb19989', 'p2'],
        format: 'all',
      }),
    )
    expect(screen.getByRole('button', { name: /Player A: MA Starc/i })).toBeInTheDocument()
  })

  it('debounces rapid typing so only one search request is issued', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q) return directoryPage([{ player_id: 'ba607b88', source_names: ['V Kohli'] }])
      if ((query.limit ?? 20) <= 2) return directoryPage(directory.items.slice(0, 2), 0, 6349)
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })

    fireEvent.change(input, { target: { value: 'V' } })
    fireEvent.change(input, { target: { value: 'Vi' } })
    fireEvent.change(input, { target: { value: 'Vir' } })

    // Still inside the debounce window: the query has not been sent yet.
    expect(
      mockedGetPlayerDirectory.mock.calls.filter((call) => call[0]?.q !== undefined),
    ).toHaveLength(0)

    await waitFor(
      () =>
        expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({
          q: 'Vir',
          limit: 20,
          offset: 0,
        }),
      { timeout: 2000 },
    )
    const searchCalls = mockedGetPlayerDirectory.mock.calls.filter(
      (call) => call[0]?.q !== undefined,
    )
    expect(searchCalls).toHaveLength(1)
  })

  it('supports incremental loading with the backend offset', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Kohli') {
        if (query.offset === 0) {
          return directoryPage(
            [
              { player_id: 'p1', source_names: ['Kohli One'] },
              { player_id: 'p2', source_names: ['Kohli Two'] },
            ],
            0,
            3,
          )
        }
        return directoryPage([{ player_id: 'p3', source_names: ['Kohli Three'] }], 2, 3)
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })
    fireEvent.change(input, { target: { value: 'Kohli' } })

    const loadMore = await screen.findByRole('button', { name: /Load more players/i })
    fireEvent.click(loadMore)

    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({
        q: 'Kohli',
        limit: 20,
        offset: 2,
      }),
    )
    const listbox = screen.getByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /Kohli Three/i })).toBeInTheDocument(),
    )
    // Excluded player (Player Two is selected as Player B) is filtered from results.
    expect(within(listbox).getByRole('option', { name: /Kohli One/i })).toBeInTheDocument()
  })

  it('shows an empty state when no players match the search', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'zzzz-no-match') return directoryPage([], 0, 0)
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })
    fireEvent.change(input, { target: { value: 'zzzz-no-match' } })

    expect(await screen.findByText(/No players match "zzzz-no-match"/i)).toBeInTheDocument()
  })

  it('shows a search error state and retries', async () => {
    let failedOnce = false
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Kohli') {
        if (!failedOnce) {
          failedOnce = true
          throw new NetworkError(new Error('search failed'))
        }
        return directoryPage([{ player_id: 'ba607b88', source_names: ['V Kohli'] }])
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })
    fireEvent.change(input, { target: { value: 'Kohli' } })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not search players/i)
    fireEvent.click(screen.getByRole('button', { name: /Retry search/i }))

    const listbox = screen.getByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /V Kohli/i })).toBeInTheDocument(),
    )
  })

  it('ignores a stale response that resolves after a newer search', async () => {
    let resolveSlow!: (response: PlayerDirectoryResponse) => void
    mockedGetPlayerDirectory.mockImplementation((query = {}) => {
      if (query.q === 'Slow') {
        return new Promise<PlayerDirectoryResponse>((resolve) => { resolveSlow = resolve })
      }
      if (query.q === 'Fast') {
        return Promise.resolve(directoryPage([{ player_id: 'fast-id', source_names: ['Fast Player'] }]))
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return Promise.resolve(directoryPage(directory.items.slice(0, 2), 0, directory.total_items))
      }
      return Promise.resolve(directoryPage(directory.items))
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('button', { name: /Player A: Player One/i }))
    const input = await screen.findByRole('searchbox', { name: /Search player a players/i })

    fireEvent.change(input, { target: { value: 'Slow' } })
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({ q: 'Slow', limit: 20, offset: 0 }),
      { timeout: 2000 },
    )
    fireEvent.change(input, { target: { value: 'Fast' } })
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith({ q: 'Fast', limit: 20, offset: 0 }),
      { timeout: 2000 },
    )

    const listbox = screen.getByRole('listbox', { name: /Player A players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /Fast Player/i })).toBeInTheDocument(),
    )

    // Late stale response must not overwrite newer results.
    resolveSlow(directoryPage([{ player_id: 'slow-id', source_names: ['Stale Player'] }]))
    await waitFor(() =>
      expect(within(listbox).queryByRole('option', { name: /Stale Player/i })).not.toBeInTheDocument(),
    )
  })
})

describe('PlayerComparisonPage recommendations', () => {
  it('displays real overview top scorers and top wicket takers with Overall Career labels', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    expect(await screen.findByText('V Kohli')).toBeInTheDocument()
    expect(screen.getByText('JM Anderson')).toBeInTheDocument()
    expect(screen.getByText(/28,266 Runs/)).toBeInTheDocument()
    expect(screen.getByText(/950 Wickets/)).toBeInTheDocument()
    expect(screen.getAllByText('Overall Career').length).toBeGreaterThanOrEqual(2)
  })

  it('adds a top wicket taker recommendation by canonical id and respects the five-player limit', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    fireEvent.click(await screen.findByRole('button', { name: /Add JM Anderson to comparison/i }))
    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['p1', 'p2', 'd12143bf'],
        format: 'all',
      }),
    )

    fireEvent.click(await screen.findByRole('button', { name: /Add SCJ Broad to comparison/i }))
    fireEvent.click(await screen.findByRole('button', { name: /Add V Kohli to comparison/i }))

    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['p1', 'p2', 'd12143bf', 'eba6a852', 'ba607b88'],
        format: 'all',
      }),
    )
    await waitFor(() =>
      expect(screen.getAllByText(/Maximum of five players reached/i).length).toBeGreaterThan(0),
    )
    expect(screen.getByRole('button', { name: /V Kohli is already selected/i })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Maximum of five players reached.*JE Root/i })).toBeDisabled()
  })
})

describe('PlayerComparisonPage adding 3rd to 5th players via search', () => {
  it('adds any directory player as the 3rd, 4th and 5th player through server-side search', async () => {
    const extraPlayers: Record<string, { player_id: string; source_names: string[] }[]> = {
      Alpha: [{ player_id: 'x1', source_names: ['Alpha Player'] }],
      Beta: [{ player_id: 'x2', source_names: ['Beta Player'] }],
      Gamma: [{ player_id: 'x3', source_names: ['Gamma Player'] }],
    }
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q && extraPlayers[query.q]) {
        return directoryPage(extraPlayers[query.q], 0, extraPlayers[query.q].length)
      }
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    // Add the 3rd, 4th and 5th players by searching the full directory (not via recommendations).
    const addPicker = await screen.findByRole('button', { name: /Add player: Select player/i })
    for (const [id, name] of [
      ['Alpha', 'Alpha Player'],
      ['Beta', 'Beta Player'],
      ['Gamma', 'Gamma Player'],
    ]) {
      fireEvent.click(addPicker)
      const input = await screen.findByRole('searchbox', { name: /Search add player players/i })
      fireEvent.change(input, { target: { value: id } })
      const listbox = await screen.findByRole('listbox', { name: /Add player players/i })
      await waitFor(
        () => expect(within(listbox).getByRole('option', { name: new RegExp(name) })).toBeInTheDocument(),
        { timeout: 2000 },
      )
      fireEvent.click(within(listbox).getByRole('option', { name: new RegExp(name) }))
      await waitFor(() =>
        expect(screen.getByRole('button', { name: new RegExp(`Remove ${name}`) })).toBeInTheDocument(),
      )
    }

    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['p1', 'p2', 'x1', 'x2', 'x3'],
        format: 'all',
      }),
    )
    expect(screen.getAllByText(/Maximum of five players reached/i).length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: /Add player: Select player/i })).not.toBeInTheDocument()
  })

  it('excludes already-selected players from the add-player picker results', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (query.q === 'Player') return directoryPage(directory.items, 0, directory.total_items)
      if (!query.q && (query.limit ?? 20) <= 2) {
        return directoryPage(directory.items.slice(0, 2), 0, directory.total_items)
      }
      return directoryPage(directory.items)
    })

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    // 3rd player picker is available after the default two-player selection.
    const addPicker = await screen.findByRole('button', { name: /Add player: Select player/i })
    fireEvent.click(addPicker)
    const input = await screen.findByRole('searchbox', { name: /Search add player players/i })
    fireEvent.change(input, { target: { value: 'Player' } })
    const listbox = await screen.findByRole('listbox', { name: /Add player players/i })
    await waitFor(() => expect(within(listbox).getAllByRole('option').length).toBeGreaterThan(0), {
      timeout: 2000,
    })
    const optionNames = within(listbox)
      .getAllByRole('option')
      .map((option) => option.textContent ?? '')
    expect(optionNames).toContain('Player Threep3')
    expect(optionNames).not.toContain('Player Onep1')
    expect(optionNames).not.toContain('Player Twop2')
  })
})

describe('PlayerComparisonPage graph colours', () => {
  it('assigns distinct colours to five compared players in charts', async () => {
    mockedGetPlayerComparison.mockResolvedValue(
      comparison(['p1', 'p2', 'p3', 'p4', 'p5']),
    )

    render(<PlayerComparisonPage onNavigate={vi.fn()} />)
    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))

    // Add three more players via recommendations to reach five.
    fireEvent.click(await screen.findByRole('button', { name: /Add V Kohli to comparison/i }))
    fireEvent.click(await screen.findByRole('button', { name: /Add JE Root to comparison/i }))
    fireEvent.click(await screen.findByRole('button', { name: /Add JM Anderson to comparison/i }))

    const barChart = await screen.findByRole('img', { name: /Batting average for batting/i })
    await waitFor(() =>
      expect(barChart.querySelectorAll('rect')).toHaveLength(5),
    )
    const rects = Array.from(barChart.querySelectorAll('rect'))
    const fills = rects.map((node) => node.getAttribute('fill'))
    expect(fills).toEqual([
      PLAYER_COMPARISON_PALETTE[0],
      PLAYER_COMPARISON_PALETTE[1],
      PLAYER_COMPARISON_PALETTE[2],
      PLAYER_COMPARISON_PALETTE[3],
      PLAYER_COMPARISON_PALETTE[4],
    ])
  })
})

describe('PlayerComparisonPage contextual player selection', () => {
  const kohli = {
    player_id: 'ba607b88',
    source_names: ['V Kohli'],
    country: 'India',
  }

  function primeContextMocks() {
    mockedGetPlayerDetail.mockImplementation(async (playerId: string) => {
      if (playerId === kohli.player_id) return kohli
      throw new ApiError(404, 'Player not found')
    })
  }

  it('preselects the contextual canonical player as Player A and keeps Player B selectable', async () => {
    primeContextMocks()

    render(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: V Kohli/i })).toBeInTheDocument(),
    )
    expect(mockedGetPlayerDetail).toHaveBeenCalledWith('ba607b88')
    // Player B is primed to the existing default (first directory entry not equal to Player A).
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player B: Player One/i })).toBeInTheDocument(),
    )
    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['ba607b88', 'p1'],
        format: 'all',
      }),
    )
  })

  it('never resolves the contextual player as Player B when it is the default first entry', async () => {
    mockedGetPlayerDirectory.mockImplementation(async (query = {}) => {
      if (!query.q && (query.limit ?? 20) <= 2) {
        return {
          // Directory's first entry is the profile player itself.
          items: [
            { player_id: 'ba607b88', source_names: ['V Kohli'] },
            { player_id: 'p2', source_names: ['Player Two'] },
          ],
          total_items: directory.total_items,
          limit: query.limit ?? 20,
          offset: query.offset ?? 0,
        }
      }
      return directory
    })
    primeContextMocks()

    render(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: V Kohli/i })).toBeInTheDocument(),
    )
    expect(screen.getByRole('button', { name: /Player B: Player Two/i })).toBeInTheDocument()
    expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
      playerIds: ['ba607b88', 'p2'],
      format: 'all',
    })
  })

  it('keeps manual selection working after a contextual preselect without overwriting it', async () => {
    primeContextMocks()

    const { rerender } = render(
      <PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />,
    )
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: V Kohli/i })).toBeInTheDocument(),
    )

    // User changes Player B manually.
    fireEvent.click(screen.getByRole('button', { name: /Player B: Player One/i }))
    const listbox = await screen.findByRole('listbox', { name: /Player B players/i })
    await waitFor(() =>
      expect(within(listbox).getByRole('option', { name: /Player Three/i })).toBeInTheDocument(),
    )
    fireEvent.click(within(listbox).getByRole('option', { name: /Player Three/i }))

    await waitFor(() =>
      expect(mockedGetPlayerComparison).toHaveBeenLastCalledWith({
        playerIds: ['ba607b88', 'p3'],
        format: 'all',
      }),
    )

    // A parent re-render with the same contextual id must not reset the manual choice.
    rerender(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />)
    expect(screen.getByRole('button', { name: /Player B: Player Three/i })).toBeInTheDocument()
    expect(mockedGetPlayerDetail).toHaveBeenCalledTimes(1)
  })

  it('handles an invalid contextual player id safely and keeps manual selection available', async () => {
    primeContextMocks()

    render(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="unknown-player" />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not be found/i)
    // Default comparison still loads with the standard first two players.
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: Player One/i })).toBeInTheDocument(),
    )
    expect(screen.getByRole('button', { name: /Player B: Player Two/i })).toBeInTheDocument()
  })

  it('handles a lookup failure with retry and still allows manual selection', async () => {
    mockedGetPlayerDetail
      .mockRejectedValueOnce(new NetworkError(new Error('lookup failed')))
      .mockResolvedValueOnce(kohli)

    render(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not load player/i)
    // Manual defaults are still available even though the lookup failed.
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: Player One/i })).toBeInTheDocument(),
    )

    fireEvent.click(screen.getByRole('button', { name: /retry player lookup/i }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: V Kohli/i })).toBeInTheDocument(),
    )
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('ignores blank contextual ids and behaves like a direct visit', async () => {
    render(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="   " />)

    await waitFor(() => expect(screen.getAllByText('P1').length).toBeGreaterThan(0))
    expect(mockedGetPlayerDetail).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Player A: Player One/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Player B: Player Two/i })).toBeInTheDocument()
  })

  it('supports a different contextual player id on a subsequent navigation', async () => {
    mockedGetPlayerDetail.mockImplementation(async (playerId: string) => {
      if (playerId === kohli.player_id) return kohli
      if (playerId === 'a343262c') {
        return { player_id: 'a343262c', source_names: ['JE Root'], country: 'England' }
      }
      throw new ApiError(404, 'Player not found')
    })

    const { rerender } = render(
      <PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="ba607b88" />,
    )
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: V Kohli/i })).toBeInTheDocument(),
    )

    rerender(<PlayerComparisonPage onNavigate={vi.fn()} initialPlayerId="a343262c" />)
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Player A: JE Root/i })).toBeInTheDocument(),
    )
  })
})
