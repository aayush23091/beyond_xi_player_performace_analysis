import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getOverview } from '../../../services/overview'
import type { OverviewResponse } from '../../../types/api'
import PlayerRecommendations from './PlayerRecommendations'

vi.mock('../../../services/overview', () => ({
  getOverview: vi.fn(),
}))

const mockedGetOverview = vi.mocked(getOverview)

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

beforeEach(() => {
  mockedGetOverview.mockReset()
  mockedGetOverview.mockResolvedValue(overview)
})

describe('PlayerRecommendations', () => {
  it('shows real top run scorers and top wicket takers from the overview API', async () => {
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )

    expect(await screen.findByText('V Kohli')).toBeInTheDocument()
    expect(screen.getByText('JE Root')).toBeInTheDocument()
    expect(screen.getByText('JM Anderson')).toBeInTheDocument()
    expect(screen.getByText('SCJ Broad')).toBeInTheDocument()
    expect(screen.getByText(/28,266 Runs/)).toBeInTheDocument()
    expect(screen.getByText(/950 Wickets/)).toBeInTheDocument()
  })

  it('labels rankings as Overall Career and does not claim format filtering', async () => {
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )
    await screen.findByText('V Kohli')
    expect(screen.getAllByText('Overall Career').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText(/not filtered by the selected comparison format/i)).toBeInTheDocument()
  })

  it('adds the correct canonical player id when a recommendation is clicked', async () => {
    const onAddPlayer = vi.fn()
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={onAddPlayer} />,
    )
    await screen.findByText('V Kohli')

    fireEvent.click(screen.getByRole('button', { name: /Add V Kohli to comparison/i }))
    expect(onAddPlayer).toHaveBeenCalledWith({
      player_id: 'ba607b88',
      displayName: 'V Kohli',
      source_names: ['V Kohli'],
    })
  })

  it('prevents adding an already-selected player', async () => {
    const onAddPlayer = vi.fn()
    render(
      <PlayerRecommendations
        selectedPlayerIds={['ba607b88']}
        maxPlayers={5}
        onAddPlayer={onAddPlayer}
      />,
    )
    await screen.findByText('V Kohli')

    const selectedButton = screen.getByRole('button', { name: /V Kohli is already selected/i })
    expect(selectedButton).toBeDisabled()
    fireEvent.click(selectedButton)
    expect(onAddPlayer).not.toHaveBeenCalled()
  })

  it('disables selection actions when the five-player limit is reached', async () => {
    const onAddPlayer = vi.fn()
    render(
      <PlayerRecommendations
        selectedPlayerIds={['p1', 'p2', 'p3', 'p4', 'p5']}
        maxPlayers={5}
        onAddPlayer={onAddPlayer}
      />,
    )
    await screen.findByText('V Kohli')

    expect(screen.getByText(/Maximum of five players reached/i)).toBeInTheDocument()
    const addButton = screen.getByRole('button', { name: /Maximum of five players reached.*JM Anderson/i })
    expect(addButton).toBeDisabled()
    fireEvent.click(addButton)
    expect(onAddPlayer).not.toHaveBeenCalled()
  })

  it('never renders a recommendation without a valid canonical player id', async () => {
    mockedGetOverview.mockResolvedValue({
      ...overview,
      top_scorers: [{ player_id: '', name: 'Ghost', runs: 9999 }],
    })
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )
    await screen.findByText('JM Anderson')
    expect(screen.queryByText('Ghost')).not.toBeInTheDocument()
  })

  it('handles an overlapping player in both ranking groups without duplicating the label', async () => {
    mockedGetOverview.mockResolvedValue({
      ...overview,
      top_scorers: [{ player_id: 'same-id', name: 'All Rounder', runs: 100 }],
      top_wicket_takers: [{ player_id: 'same-id', name: 'All Rounder', wickets: 50 }],
    })
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )
    const [scorersGroup] = await screen.findAllByRole('heading', { name: /Top Run Scorers/i })
    expect(scorersGroup).toBeInTheDocument()
    expect(screen.getAllByText('All Rounder')).toHaveLength(2)
  })

  it('shows an error state and retries when the overview API fails', async () => {
    mockedGetOverview
      .mockRejectedValueOnce(new Error('overview down'))
      .mockResolvedValueOnce(overview)
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not load player recommendations/i)
    fireEvent.click(screen.getByRole('button', { name: /Retry recommendations/i }))
    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
  })

  it('groups recommendations under Top Run Scorers and Top Wicket Takers headings', async () => {
    render(
      <PlayerRecommendations selectedPlayerIds={[]} maxPlayers={5} onAddPlayer={vi.fn()} />,
    )
    await screen.findByText('V Kohli')
    const scorers = screen.getByRole('heading', { name: 'Top Run Scorers' })
    const wicketTakers = screen.getByRole('heading', { name: 'Top Wicket Takers' })
    expect(within(scorers.closest('div')?.parentElement as HTMLElement).getByText('V Kohli')).toBeInTheDocument()
    expect(within(wicketTakers.closest('div')?.parentElement as HTMLElement).getByText('JM Anderson')).toBeInTheDocument()
  })
})
