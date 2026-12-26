import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ApiError } from '../../lib/apiClient'
import {
  getPlayerDirectory,
  type PlayerDirectoryQuery,
} from '../../services/players'
import type { PlayerDirectoryResponse } from '../../types/api'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import PlayerExplorerPage from './PlayerExplorerPage'

vi.mock('../../services/players', () => ({
  getPlayerDirectory: vi.fn(),
}))

const mockedGetPlayerDirectory = vi.mocked(getPlayerDirectory)

const totalPlayers = 25

interface TestPlayer {
  player_id: string
  source_names: string[]
  country?: string | null
  date_of_birth?: string | null
  playing_role?: string | null
  batting_style?: string | null
  bowling_style?: string | null
}

const allPlayers: TestPlayer[] = Array.from({ length: totalPlayers }, (_, index) => ({
  player_id: `id-${String(index + 1).padStart(2, '0')}`,
  source_names: [`Player ${index + 1}`],
  country: null,
  date_of_birth: null,
  playing_role: null,
  batting_style: null,
  bowling_style: null,
}))

/** Simulate the backend: filter by search, rank by offset, paginate. */
function createDirectory(query: PlayerDirectoryQuery = {}): PlayerDirectoryResponse {
  const search = query.q?.trim().toLocaleLowerCase() ?? ''
  const matchingPlayers = allPlayers
    .filter(
      (player) =>
        search.length === 0 ||
        player.source_names.some((name) =>
          name.toLocaleLowerCase().includes(search),
        ),
    )
    .map((player, index) => ({
      ...player,
      rank: index + 1,
      ranking: { metric: query.category === 'bowling' ? 'wickets' : 'runs', value: 1000 - index * 10 },
    }))
  const limit = query.limit ?? 20
  const offset = query.offset ?? 0

  return {
    items: matchingPlayers.slice(offset, offset + limit),
    total_items: matchingPlayers.length,
    limit,
    offset,
  }
}

beforeEach(() => {
  mockedGetPlayerDirectory.mockReset()
  mockedGetPlayerDirectory.mockImplementation(async (query) =>
    createDirectory(query),
  )
})

describe('PlayerExplorerPage', () => {
  it('shows a loading state and then renders the real directory', async () => {
    let resolveRequest!: (response: PlayerDirectoryResponse) => void
    const request = new Promise<PlayerDirectoryResponse>((resolve) => {
      resolveRequest = resolve
    })
    mockedGetPlayerDirectory.mockReturnValue(request)

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    expect(screen.getAllByText(/loading players/i).length).toBeGreaterThan(0)
    expect(
      screen.getByText(/fetching the player directory/i),
    ).toBeInTheDocument()

    resolveRequest(createDirectory({ limit: 10, offset: 0 }))

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())
    expect(screen.getByText('id-01')).toBeInTheDocument()
    expect(screen.queryByText('Virat Kohli')).not.toBeInTheDocument()
  })

  it('requests the default ranking category and format on first load', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())
    expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
      expect.objectContaining({
        category: 'batting',
        format: 'all',
        limit: 10,
        offset: 0,
      }),
    )
  })

  it('searches the backend and resets to the first page', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.change(screen.getByPlaceholderText(/search international players/i), {
      target: { value: 'player 2' },
    })

    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ q: 'player 2', limit: 10, offset: 0 }),
      ),
    )

    expect(await screen.findByText('Player 2')).toBeInTheDocument()
    expect(screen.queryByText('Player 1')).not.toBeInTheDocument()
  })

  it('loads the next page with the backend offset and returns to the previous page', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /^next$/i }))

    await waitFor(() => expect(screen.getByText('Player 11')).toBeInTheDocument())
    expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
      expect.objectContaining({ limit: 10, offset: 10 }),
    )
    expect(screen.getByText(/Page 2 of 3/)).toBeInTheDocument()
    expect(screen.getByText(/11–20 of 25/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /^previous$/i }))

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())
    expect(screen.getByText(/Page 1 of 3/)).toBeInTheDocument()
  })

  it('changes page size and returns to the first page', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.change(screen.getByLabelText('Rows per page'), {
      target: { value: '20' },
    })

    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ limit: 20, offset: 0 }),
      ),
    )
    expect(await screen.findByText('Player 20')).toBeInTheDocument()
    expect(screen.getByText(/Page 1 of 2/)).toBeInTheDocument()
  })

  it('shows an error state and retries the request', async () => {
    mockedGetPlayerDirectory.mockRejectedValueOnce(
      new ApiError(503, 'Player data unavailable'),
    )

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not load players/i)
    expect(alert).toHaveTextContent(/temporarily unavailable/i)

    mockedGetPlayerDirectory.mockResolvedValueOnce(
      createDirectory({ limit: 10, offset: 0 }),
    )

    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())
    expect(mockedGetPlayerDirectory).toHaveBeenCalledTimes(2)
  })

  it('shows an empty state for an empty directory and for a search with no matches', async () => {
    mockedGetPlayerDirectory.mockResolvedValue({
      items: [],
      total_items: 0,
      limit: 10,
      offset: 0,
    })

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    expect(
      await screen.findByText(/no players are available/i),
    ).toBeInTheDocument()

    fireEvent.change(screen.getByPlaceholderText(/search international players/i), {
      target: { value: 'nobody' },
    })

    expect(
      await screen.findByText(/no players match your search/i),
    ).toBeInTheDocument()
  })

  it('passes the real player_id when a player is selected', async () => {
    const onViewProfile = vi.fn()
    render(<PlayerExplorerPage onViewProfile={onViewProfile} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getAllByRole('button', { name: /view profile/i })[0])

    expect(onViewProfile).toHaveBeenCalledTimes(1)
    expect(onViewProfile.mock.calls[0]?.[0]).toMatchObject({
      player_id: 'id-01',
      id: 'id-01',
      displayName: 'Player 1',
    })
  })

  it('uses the deterministic display name from source_names', async () => {
    mockedGetPlayerDirectory.mockResolvedValueOnce({
      items: [
        {
          player_id: 'multi-1',
          source_names: ['Zulu Alpha', 'Alpha Zulu'],
        },
      ],
      total_items: 1,
      limit: 10,
      offset: 0,
    })

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    expect(await screen.findByText('Alpha Zulu')).toBeInTheDocument()
    expect(screen.queryByText('Zulu Alpha')).not.toBeInTheDocument()
  })

  it('renders verified profile metadata when present and — when missing', async () => {
    mockedGetPlayerDirectory.mockResolvedValueOnce({
      items: [
        {
          player_id: 'ba607b88',
          source_names: ['V Kohli'],
          country: 'India',
          date_of_birth: '1988-11-05',
          playing_role: 'Batter',
          batting_style: 'Right-hand bat',
          bowling_style: 'Right-arm medium',
          rank: 1,
          ranking: { metric: 'runs', value: 28266 },
        },
        {
          player_id: 'unknown-id',
          source_names: ['Unknown Player'],
          rank: 2,
          ranking: { metric: 'runs', value: null },
        },
      ],
      total_items: 2,
      limit: 10,
      offset: 0,
    })

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(screen.getByText('India')).toBeInTheDocument()
    // Age is derived from the date of birth, never displayed as a stored value.
    expect(screen.getByText('Right-hand bat')).toBeInTheDocument()
    expect(screen.getByText('Right-arm medium')).toBeInTheDocument()
    expect(screen.getAllByText('Batter').length).toBeGreaterThan(0)
    expect(screen.getByText('28,266')).toBeInTheDocument()
    expect(screen.getByText('#1')).toBeInTheDocument()
    expect(screen.getByText('#2')).toBeInTheDocument()
    // Missing metadata is rendered honestly as an em dash, never "Unavailable".
    expect(screen.queryByText('Unavailable')).not.toBeInTheDocument()
    expect(screen.getAllByText('—').length).toBeGreaterThan(0)
  })

  it('switches between list and grid display', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /grid view/i }))

    expect(
      screen.getAllByText('1 source name').length,
    ).toBeGreaterThan(0)
    expect(screen.getByText('id-01')).toBeInTheDocument()
  })
})

describe('PlayerExplorerPage category and format ranking', () => {
  it('requests bowling rankings with wickets when Bowling is selected', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Bowling' }))

    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'bowling', offset: 0 }),
      ),
    )
  })

  it('requests format-specific statistics when the format changes', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'odi', offset: 0 }),
      ),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Test' }))
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'test', offset: 0 }),
      ),
    )

    fireEvent.click(screen.getByRole('button', { name: 'T20I' }))
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ format: 't20i', offset: 0 }),
      ),
    )
  })

  it('resets to the first page when category or format changes', async () => {
    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /^next$/i }))
    await waitFor(() => expect(screen.getByText('Player 11')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))

    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'odi', offset: 0 }),
      ),
    )
  })

  it('renders the backend order and rank indicators rather than re-sorting in the frontend', async () => {
    mockedGetPlayerDirectory.mockResolvedValueOnce({
      items: [
        {
          player_id: 'p-low',
          source_names: ['Low Runs'],
          rank: 2,
          ranking: { metric: 'runs', value: 10 },
        },
        {
          player_id: 'p-high',
          source_names: ['High Runs'],
          rank: 1,
          ranking: { metric: 'runs', value: 500 },
        },
      ],
      total_items: 2,
      limit: 10,
      offset: 0,
    })

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('Low Runs')).toBeInTheDocument())
    const rows = screen.getAllByRole('row')
    // Header row + two data rows; the order follows the API response.
    expect(rows[1]).toHaveTextContent('Low Runs')
    expect(rows[2]).toHaveTextContent('High Runs')
    expect(rows[1]).toHaveTextContent('10')
    expect(rows[2]).toHaveTextContent('500')
    expect(rows[1]).toHaveTextContent('#2')
    expect(rows[2]).toHaveTextContent('#1')
  })

  it('ignores stale responses that resolve after a newer category request', async () => {
    let resolveStale!: (response: PlayerDirectoryResponse) => void
    const staleRequest = new Promise<PlayerDirectoryResponse>((resolve) => {
      resolveStale = resolve
    })
    mockedGetPlayerDirectory.mockImplementation((query = {}) => {
      if (query.category === 'bowling' && query.format === 'all') {
        return staleRequest
      }
      if (query.category === 'bowling' && query.format === 'odi') {
        return Promise.resolve({
          items: [
            {
              player_id: 'fresh-id',
              source_names: ['Fresh Player'],
              rank: 1,
              ranking: { metric: 'wickets', value: 1 },
            },
          ],
          total_items: 1,
          limit: 10,
          offset: 0,
        })
      }
      return Promise.resolve(createDirectory(query))
    })

    render(<PlayerExplorerPage onViewProfile={vi.fn()} />)
    await waitFor(() => expect(screen.getByText('Player 1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Bowling' }))
    await waitFor(() =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'bowling' }),
      ),
    )
    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))

    await waitFor(() => expect(screen.getByText('Fresh Player')).toBeInTheDocument())

    resolveStale({
      items: [
        {
          player_id: 'stale-id',
          source_names: ['Stale Player'],
          rank: 1,
          ranking: { metric: 'wickets', value: 1 },
        },
      ],
      total_items: 1,
      limit: 10,
      offset: 0,
    })
    await waitFor(() =>
      expect(screen.queryByText('Stale Player')).not.toBeInTheDocument(),
    )
    expect(screen.getByText('Fresh Player')).toBeInTheDocument()
  })
})
