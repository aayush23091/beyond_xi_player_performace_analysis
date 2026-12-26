import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import { getOverview } from '../../services/overview'
import type { OverviewResponse } from '../../types/api'
import OverviewPage from './OverviewPage'

vi.mock('../../services/overview', () => ({
  getOverview: vi.fn(),
}))

const mockedGetOverview = vi.mocked(getOverview)

const overview: OverviewResponse = {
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
  top_scorers: [
    { player_id: 'p1', name: 'Player One', runs: 15000 },
    { player_id: 'p2', name: null, runs: 12000 },
  ],
  top_wicket_takers: [
    { player_id: 'p3', name: 'Player Three', wickets: 450 },
  ],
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
  mockedGetOverview.mockReset()
})

describe('OverviewPage', () => {
  it('shows a loading state without fabricated values before the response', async () => {
    let resolveRequest!: (response: OverviewResponse) => void
    mockedGetOverview.mockReturnValue(
      new Promise<OverviewResponse>((resolve) => {
        resolveRequest = resolve
      }),
    )

    render(<OverviewPage onNavigate={vi.fn()} />)

    expect(screen.getByText(/loading overview data/i)).toBeInTheDocument()
    expect(screen.queryByText('345,678')).not.toBeInTheDocument()

    resolveRequest(overview)
    await waitFor(() => expect(screen.getByText(/Players Analysed/)).toBeInTheDocument())
  })

  it('renders real overview metrics, top performers and recent matches', async () => {
    mockedGetOverview.mockResolvedValue(overview)

    render(<OverviewPage onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText(/Players Analysed/)).toBeInTheDocument())
    expect(screen.getByText('42')).toBeInTheDocument()
    expect(screen.getAllByText('1.2K').length).toBeGreaterThan(0)
    expect(screen.getByText('345.68K')).toBeInTheDocument()
    expect(screen.getByText('9.88K')).toBeInTheDocument()
    expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Team A vs Team B/).length).toBeGreaterThan(0)
  })

  it('does not render the Dataset Coverage section or internal diagnostics', async () => {
    mockedGetOverview.mockResolvedValue(overview)

    render(<OverviewPage onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText(/Players Analysed/)).toBeInTheDocument())
    expect(screen.queryByText(/Dataset coverage/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/snapshot-1/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Unique matches/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Parquet snapshot/i)).not.toBeInTheDocument()
  })

  it('renders unavailable indicators for null totals', async () => {
    mockedGetOverview.mockResolvedValue({
      ...overview,
      summary: { ...overview.summary, total_runs: null, total_wickets: null },
    })

    render(<OverviewPage onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText(/Total Runs/)).toBeInTheDocument())
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(2)
  })

  it('renders empty states without inventing placeholder statistics', async () => {
    mockedGetOverview.mockResolvedValue({
      ...overview,
      top_scorers: [],
      top_wicket_takers: [],
      recent_matches: [],
    })

    render(<OverviewPage onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText(/No recent matches are available/)).toBeInTheDocument())
    expect(screen.getByText(/No performers are available/)).toBeInTheDocument()
    expect(screen.getByText(/Recent match list is empty/)).toBeInTheDocument()
  })

  it('renders overall top scorers and overall top wicket takers without format filtering', async () => {
    mockedGetOverview.mockResolvedValue(overview)

    render(<OverviewPage onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText(/Players Analysed/)).toBeInTheDocument())
    expect(screen.getByRole('heading', { name: 'Top Performers' })).toBeInTheDocument()
    expect(screen.getByText('Overall Career Rankings')).toBeInTheDocument()
    expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
    expect(screen.getByText('15,000')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/Rank performers by/i), { target: { value: 'wicket_takers' } })
    expect(screen.getByText('Player Three')).toBeInTheDocument()
    expect(screen.getByText('450')).toBeInTheDocument()

    expect(screen.queryByRole('group', { name: /Top performers format/i })).not.toBeInTheDocument()
  })

  it('shows an error state and retries', async () => {
    mockedGetOverview
      .mockRejectedValueOnce(new ApiError(503, 'Overview data unavailable'))
      .mockResolvedValueOnce(overview)

    render(<OverviewPage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent(/Could not load overview/)
    expect(screen.getByText(/temporarily unavailable/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))

    await waitFor(() => expect(screen.getAllByText('Player One').length).toBeGreaterThan(0))
    expect(mockedGetOverview).toHaveBeenCalledTimes(2)
    expect(mockedGetOverview).toHaveBeenCalledWith()
  })

  it('shows network errors without falling back to mock values', async () => {
    mockedGetOverview.mockRejectedValue(new NetworkError(new Error('connect ECONNREFUSED')))

    render(<OverviewPage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent(/Network error/)
    expect(screen.queryByText('Player One')).not.toBeInTheDocument()
  })
})
