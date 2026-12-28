import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { ApiError, NetworkError } from '../../lib/apiClient'
import {
  getPlayerDetail,
  getPlayerStatistics,
} from '../../services/players'
import type {
  PlayerResponse,
  PlayerStatisticsRecord,
  PlayerStatisticsResponse,
} from '../../types/api'
import { vi, beforeEach, describe, expect, it } from 'vitest'
import PlayerProfilePage from './PlayerProfilePage'

vi.mock('../../services/players', () => ({
  getPlayerDetail: vi.fn(),
  getPlayerStatistics: vi.fn(),
}))

const mockedGetPlayerDetail = vi.mocked(getPlayerDetail)
const mockedGetPlayerStatistics = vi.mocked(getPlayerStatistics)

const detailResponse = {
  player_id: 'ba607b88',
  source_names: ['V Kohli'],
}

const verifiedDetailResponse: PlayerResponse = {
  player_id: 'ba607b88',
  source_names: ['V Kohli'],
  country: 'India',
  date_of_birth: '1988-11-05',
  playing_role: 'Batter',
  batting_style: 'Right-hand bat',
  bowling_style: 'Right-arm medium',
  profile_source: 'en.wikipedia.org',
  profile_source_id: 'Virat Kohli',
  profile_verified_at: '2026-12-22T00:00:00+00:00',
}

const PHOTO_URL =
  'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Virat_Kohli_2023.jpg/320px-Virat_Kohli_2023.jpg'
const PHOTO_SOURCE_URL =
  'https://commons.wikimedia.org/wiki/File:Virat_Kohli_2023.jpg'

const photoDetailResponse: PlayerResponse = {
  ...verifiedDetailResponse,
  photo_url: PHOTO_URL,
  photo_source: 'commons.wikimedia.org',
  photo_source_url: PHOTO_SOURCE_URL,
  photo_license: 'CC BY-SA 4.0',
  photo_license_url: 'https://creativecommons.org/licenses/by-sa/4.0',
  photo_attribution: 'Example User',
  photo_description: 'Virat Kohli in 2023',
  photo_verified_at: '2026-12-26T00:00:00+00:00',
}

function makeRecord(
  overrides: Partial<PlayerStatisticsRecord>,
): PlayerStatisticsRecord {
  return {
    player_id: 'ba607b88',
    format: 'all',
    year: null,
    opposition: null,
    venue_id: null,
    venue: null,
    super_over: false,
    matches: null,
    batting_innings: null,
    batting_runs: null,
    batting_runs_complete: null,
    batting_balls_faced: null,
    batting_balls_faced_complete: null,
    batting_outs: null,
    batting_not_outs: null,
    batting_average: null,
    batting_strike_rate: null,
    batting_highest_score: null,
    batting_fifties: null,
    batting_hundreds: null,
    batting_ducks: null,
    batting_fours: null,
    batting_sixes: null,
    batting_boundaries_complete: null,
    bowling_innings: null,
    bowling_legal_balls: null,
    bowling_legal_balls_complete: null,
    bowling_runs_conceded: null,
    bowling_runs_conceded_complete: null,
    bowling_wickets: null,
    bowling_wickets_complete: null,
    bowling_unclassified_dismissals: null,
    bowling_average: null,
    bowling_economy_rate: null,
    bowling_strike_rate: null,
    bowling_maidens: null,
    bowling_maidens_complete: null,
    fielding_innings: null,
    fielding_dismissals: null,
    fielding_catches: null,
    fielding_run_outs: null,
    fielding_stumpings: null,
    ...overrides,
  }
}

const careerRecord = makeRecord({
  format: 'all',
  matches: 549,
  batting_innings: 629,
  batting_runs: 28266,
  batting_runs_complete: true,
  batting_balls_faced: 35484,
  batting_balls_faced_complete: true,
  batting_outs: 539,
  batting_not_outs: 90,
  batting_average: 52.44,
  batting_strike_rate: 79.66,
  batting_highest_score: 254,
  batting_fifties: 146,
  batting_hundreds: 85,
  batting_ducks: 41,
  batting_fours: 2782,
  batting_sixes: 329,
  batting_boundaries_complete: true,
  bowling_innings: 74,
  bowling_legal_balls: 989,
  bowling_legal_balls_complete: true,
  bowling_runs_conceded: 968,
  bowling_runs_conceded_complete: true,
  bowling_wickets: 9,
  bowling_wickets_complete: true,
  bowling_unclassified_dismissals: 0,
  bowling_average: 107.56,
  bowling_economy_rate: 5.87,
  bowling_strike_rate: 109.89,
  bowling_maidens: 3,
  bowling_maidens_complete: true,
  fielding_innings: 286,
  fielding_dismissals: 369,
  fielding_catches: 342,
  fielding_run_outs: 27,
  fielding_stumpings: 0,
})

const superOverCareerRecord = makeRecord({
  format: 'all',
  super_over: true,
  matches: 1,
  batting_runs: 6,
  batting_average: null,
  bowling_wickets: 0,
})

function statisticsResponse(
  items: PlayerStatisticsRecord[],
  scope: PlayerStatisticsResponse['scope'] = 'career',
  formatFilter: PlayerStatisticsResponse['format_filter'] = null,
): PlayerStatisticsResponse {
  return {
    player_id: 'ba607b88',
    scope,
    format_filter: formatFilter,
    items,
  }
}

const careerResponse = statisticsResponse([superOverCareerRecord, careerRecord])

const emptyResponse = statisticsResponse([])

const testYearlyItems: PlayerStatisticsRecord[] = [
  makeRecord({
    format: 'test',
    year: 2023,
    matches: 10,
    batting_innings: 16,
    batting_runs: 900,
    batting_outs: 14,
    batting_balls_faced: 1800,
    bowling_innings: 2,
    bowling_legal_balls: 120,
    bowling_runs_conceded: 80,
    bowling_wickets: 4,
  }),
  makeRecord({
    format: 'test',
    year: 2024,
    matches: 8,
    batting_innings: 12,
    batting_runs: 600,
    batting_outs: 10,
    batting_balls_faced: 1200,
    bowling_innings: 1,
    bowling_legal_balls: 60,
    bowling_runs_conceded: 30,
    bowling_wickets: 2,
  }),
]

const odiYearlyItems: PlayerStatisticsRecord[] = [
  makeRecord({
    format: 'odi',
    year: 2022,
    matches: 20,
    batting_innings: 20,
    batting_runs: 1200,
    batting_outs: 20,
    batting_balls_faced: 1500,
    bowling_innings: 1,
    bowling_legal_balls: 30,
    bowling_runs_conceded: 24,
    bowling_wickets: 1,
  }),
]

const t20iYearlyItems: PlayerStatisticsRecord[] = [
  makeRecord({
    format: 't20i',
    year: 2021,
    matches: 15,
    batting_innings: 15,
    batting_runs: 450,
    batting_outs: 12,
    batting_balls_faced: 360,
    bowling_innings: 0,
    bowling_legal_balls: 0,
    bowling_runs_conceded: 0,
    bowling_wickets: 0,
  }),
]

const oppositionItems: PlayerStatisticsRecord[] = [
  makeRecord({
    format: 'odi',
    opposition: 'Australia',
    matches: 16,
    batting_runs: 900,
  }),
  makeRecord({
    format: 'test',
    opposition: 'Australia',
    matches: 12,
    batting_runs: 700,
  }),
  makeRecord({
    format: 'odi',
    opposition: 'England',
    matches: 10,
    batting_runs: 500,
  }),
  makeRecord({
    format: 'odi',
    opposition: 'Australia',
    super_over: true,
    matches: 1,
    batting_runs: 9999,
  }),
]

interface MockOptions {
  detail?: PlayerResponse
  career?: PlayerStatisticsResponse
  opposition?: PlayerStatisticsResponse
  yearlyByFormat?: Partial<Record<'test' | 'odi' | 't20i', PlayerStatisticsRecord[]>>
}

function mockAll(options: MockOptions = {}) {
  mockedGetPlayerDetail.mockResolvedValue(options.detail ?? detailResponse)
  mockedGetPlayerStatistics.mockImplementation(async (_playerId, query) => {
    if (query.scope === 'career') {
      if (query.format) {
        return statisticsResponse(
          options.yearlyByFormat?.[query.format] ?? [],
          'format',
          query.format,
        )
      }
      return options.career ?? careerResponse
    }
    if (query.scope === 'opposition') return options.opposition ?? emptyResponse
    if (query.scope === 'yearly') {
      const format = query.format ?? 'test'
      return statisticsResponse(
        options.yearlyByFormat?.[format] ?? [],
        'yearly',
        query.format ?? null,
      )
    }
    return emptyResponse
  })
}

function mockYearly(options: MockOptions = {}) {
  mockedGetPlayerDetail.mockResolvedValue(options.detail ?? detailResponse)
  mockedGetPlayerStatistics.mockImplementation(async (_playerId, query) => {
    if (query.scope === 'career' && query.format == null) {
      return options.career ?? careerResponse
    }
    if (query.scope === 'opposition') return options.opposition ?? emptyResponse
    if (query.scope === 'yearly' && query.format) {
      return statisticsResponse(
        options.yearlyByFormat?.[query.format] ?? [],
        'yearly',
        query.format,
      )
    }
    return emptyResponse
  })
}

beforeEach(() => {
  vi.mocked(getPlayerDetail).mockReset()
  vi.mocked(getPlayerStatistics).mockReset()
})

describe('PlayerProfilePage', () => {
  it('shows a loading state while fetching the profile', async () => {
    let resolveDetail!: (value: PlayerResponse) => void
    const detailPromise = new Promise<PlayerResponse>((resolve) => {
      resolveDetail = resolve
    })
    mockedGetPlayerDetail.mockReturnValue(detailPromise)
    mockedGetPlayerStatistics.mockResolvedValue(careerResponse)

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    expect(await screen.findByText(/loading player profile/i)).toBeInTheDocument()

    resolveDetail(detailResponse)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
  })

  it('renders real player information and career statistics', async () => {
    mockAll({ detail: detailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const careerStats = screen.getByLabelText('Career statistics')
    expect(within(careerStats).getByText('549')).toBeInTheDocument()
    expect(within(careerStats).getByText('28,266')).toBeInTheDocument()
    expect(within(careerStats).getByText('52.4')).toBeInTheDocument()
    expect(within(careerStats).getByText('79.7')).toBeInTheDocument()
    expect(within(careerStats).getByText('85')).toBeInTheDocument()
    expect(within(careerStats).getByText('254')).toBeInTheDocument()
  })

  it('uses the exact canonical player id in API requests and excludes super-over rows', async () => {
    mockAll({ detail: detailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(mockedGetPlayerDetail).toHaveBeenCalledWith('ba607b88')
    expect(mockedGetPlayerStatistics).toHaveBeenCalledWith('ba607b88', {
      scope: 'career',
      format: null,
    })
    expect(mockedGetPlayerStatistics).toHaveBeenCalledWith('ba607b88', {
      scope: 'opposition',
      format: null,
    })
    const careerStats = screen.getByLabelText('Career statistics')
    // The super-over row carries 6 runs; it must not replace the career total.
    expect(within(careerStats).getByText('28,266')).toBeInTheDocument()
    expect(within(careerStats).queryByText('6')).not.toBeInTheDocument()
  })

  it('shows an unknown player state for a 404', async () => {
    mockedGetPlayerDetail.mockRejectedValue(new ApiError(404, 'Player not found'))
    mockedGetPlayerStatistics.mockResolvedValue(emptyResponse)

    render(<PlayerProfilePage playerId="does-not-exist" onNavigate={vi.fn()} />)

    await waitFor(() =>
      expect(screen.getByText(/unknown player/i)).toBeInTheDocument(),
    )
    expect(screen.getByText(/no player exists with the identifier/i)).toBeInTheDocument()
  })

  it('shows an error and retry button on network failure', async () => {
    mockedGetPlayerDetail.mockRejectedValue(
      new NetworkError(new Error('connect ECONNREFUSED')),
    )
    mockedGetPlayerStatistics.mockResolvedValue(emptyResponse)

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() =>
      expect(screen.getByText(/could not load player profile/i)).toBeInTheDocument(),
    )
    expect(screen.getByText(/network error/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^retry$/i })).toBeInTheDocument()
  })

  it('retries failed requests when the retry button is clicked', async () => {
    mockedGetPlayerDetail
      .mockRejectedValueOnce(new NetworkError(new Error('connect ECONNREFUSED')))
      .mockResolvedValueOnce(detailResponse)
    mockedGetPlayerStatistics.mockResolvedValue(careerResponse)

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /^retry$/i })).toBeInTheDocument(),
    )
    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(mockedGetPlayerDetail).toHaveBeenCalledTimes(2)
  })

  it('shows unavailable state when statistics are empty and never renders null as zero', async () => {
    mockYearly({ detail: detailResponse, career: emptyResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const careerStats = screen.getByLabelText('Career statistics')
    expect(within(careerStats).getAllByText('—').length).toBeGreaterThan(0)
    expect(within(careerStats).queryByText('0')).not.toBeInTheDocument()
  })

  it('removes the Format Breakdown, Conditions and Recent Form sections', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    await waitFor(() =>
      expect(screen.getByRole('img', { name: /real test average trend/i })).toBeInTheDocument(),
    )
    expect(screen.queryByText(/format breakdown/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/conditions/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/recent form/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/home vs\. away/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/not available from backend/i)).not.toBeInTheDocument()
  })

  it('positions the format selector with the graph section and scopes it there', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const selector = screen.getByRole('group', { name: /graph format/i })
    const graphSection = screen.getByRole('region', { name: /performance graphs/i })
    expect(graphSection).toContainElement(selector)
    const careerStats = screen.getByLabelText('Career statistics')
    expect(careerStats).not.toContainElement(selector)
  })

  it('renders batting and bowling graphs from real yearly API data for the selected format', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems, odi: odiYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())

    // Default format is Test.
    const testBattingChart = await screen.findByRole('img', {
      name: /real test average trend from yearly statistics/i,
    })
    expect(testBattingChart).toBeInTheDocument()
    expect(testBattingChart).toHaveTextContent('2023')
    expect(testBattingChart).toHaveTextContent('2024')
    expect(testBattingChart).toHaveTextContent('64.3')

    const testBowlingChart = await screen.findByRole('img', {
      name: /real test bowling wickets trend from yearly statistics/i,
    })
    expect(testBowlingChart).toBeInTheDocument()
    expect(testBowlingChart).toHaveTextContent('4')
    expect(testBowlingChart).toHaveTextContent('2')
  })

  it('switching format updates both graphs but not the career statistics below', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems, odi: odiYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const careerBefore = screen.getByLabelText('Career statistics').textContent

    await screen.findByRole('img', { name: /real test average trend/i })

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))

    const odiBattingChart = await screen.findByRole('img', {
      name: /real odi average trend/i,
    })
    expect(odiBattingChart).toHaveTextContent('2022')
    expect(odiBattingChart).toHaveTextContent('60.0')

    const odiBowlingChart = await screen.findByRole('img', {
      name: /real odi bowling wickets trend/i,
    })
    expect(odiBowlingChart).toBeInTheDocument()
    expect(odiBowlingChart).toHaveTextContent('1')

    expect(screen.getByRole('button', { name: 'ODI' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByLabelText('Career statistics').textContent).toBe(careerBefore)
  })

  it('requests yearly statistics once per selected format and does not refetch unchanged formats', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems, odi: odiYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    await screen.findByRole('img', { name: /real test average trend/i })

    const yearlyCalls = () =>
      mockedGetPlayerStatistics.mock.calls.filter(
        ([, query]) => query.scope === 'yearly',
      ).length

    expect(yearlyCalls()).toBe(1)

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    await screen.findByRole('img', { name: /real odi average trend/i })
    expect(yearlyCalls()).toBe(2)

    // Switching to an already-fetched format still asks for that format once,
    // and clicking the active format button does not refetch.
    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    await waitFor(() => expect(yearlyCalls()).toBe(2))
  })

  it('shows the correct bowling metrics on the bowling graph', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { test: testYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    await screen.findByRole('img', { name: /real test bowling wickets trend/i })

    const bowlingGroup = screen.getByRole('group', { name: /bowling chart metric/i })
    expect(within(bowlingGroup).getByRole('button', { name: 'Wickets' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )

    fireEvent.click(within(bowlingGroup).getByRole('button', { name: 'Economy' }))
    const economyChart = await screen.findByRole('img', {
      name: /real test bowling economy trend/i,
    })
    // 6 * 80 / 120 = 4.00 ; 6 * 30 / 60 = 3.00
    expect(economyChart).toHaveTextContent('4.00')
    expect(economyChart).toHaveTextContent('3.00')

    fireEvent.click(within(bowlingGroup).getByRole('button', { name: 'Average' }))
    const averageChart = await screen.findByRole('img', {
      name: /real test bowling average trend/i,
    })
    // 80 / 4 = 20.0 ; 30 / 2 = 15.0
    expect(averageChart).toHaveTextContent('20.0')
    expect(averageChart).toHaveTextContent('15.0')
  })

  it('handles missing bowling data honestly instead of plotting zeros', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { t20i: t20iYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'T20I' }))

    await screen.findByRole('img', { name: /real t20i average trend/i })
    expect(
      screen.getByText(/no yearly t20i bowling statistics available for this player/i),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('img', { name: /bowling .* trend/i }),
    ).not.toBeInTheDocument()
  })

  it('handles graph loading, empty and error states', async () => {
    let resolveYearly!: (value: PlayerStatisticsResponse) => void
    mockedGetPlayerDetail.mockResolvedValue(detailResponse)
    mockedGetPlayerStatistics.mockImplementation(async (_playerId, query) => {
      if (query.scope === 'career' && query.format == null) return careerResponse
      if (query.scope === 'opposition') return emptyResponse
      if (query.scope === 'yearly') {
        return new Promise<PlayerStatisticsResponse>((resolve) => {
          resolveYearly = resolve
        })
      }
      return emptyResponse
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(await screen.findByText(/loading test batting statistics/i)).toBeInTheDocument()

    resolveYearly(statisticsResponse([], 'yearly', 'test'))

    expect(
      await screen.findByText(/no yearly test batting statistics available for this player/i),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/no yearly test bowling statistics available for this player/i),
    ).toBeInTheDocument()
  })

  it('shows a graph error with retry when the yearly request fails', async () => {
    mockedGetPlayerDetail.mockResolvedValue(detailResponse)
    mockedGetPlayerStatistics.mockImplementation(async (_playerId, query) => {
      if (query.scope === 'career' && query.format == null) return careerResponse
      if (query.scope === 'opposition') return emptyResponse
      if (query.scope === 'yearly') {
        throw new ApiError(503, 'Player statistics unavailable')
      }
      return emptyResponse
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(
      await screen.findByText(/could not load test graph data/i),
    ).toBeInTheDocument()
    expect(screen.getByText(/temporarily unavailable/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^retry$/i })).toBeInTheDocument()
  })

  it('does not let a stale format response overwrite a newer selection', async () => {
    const resolvers: Array<(value: PlayerStatisticsResponse) => void> = []
    mockedGetPlayerDetail.mockResolvedValue(detailResponse)
    mockedGetPlayerStatistics.mockImplementation(async (_playerId, query) => {
      if (query.scope === 'career' && query.format == null) return careerResponse
      if (query.scope === 'opposition') return emptyResponse
      if (query.scope === 'yearly') {
        return new Promise<PlayerStatisticsResponse>((resolve) => {
          resolvers.push(resolve)
        })
      }
      return emptyResponse
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    await waitFor(() => expect(resolvers).toHaveLength(1))

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    await waitFor(() => expect(resolvers).toHaveLength(2))

    // Resolve the newer ODI request first, then the older Test request.
    resolvers[1](statisticsResponse(odiYearlyItems, 'yearly', 'odi'))
    await screen.findByRole('img', { name: /real odi average trend/i })

    resolvers[0](statisticsResponse(testYearlyItems, 'yearly', 'test'))

    await waitFor(() =>
      expect(
        screen.getByRole('img', { name: /real odi average trend/i }),
      ).toBeInTheDocument(),
    )
    expect(
      screen.queryByRole('img', { name: /real test average trend/i }),
    ).not.toBeInTheDocument()
  })

  it('renders career, batting, bowling, fielding and opposition insights as charts from real data', async () => {
    mockYearly({
      detail: verifiedDetailResponse,
      career: careerResponse,
      opposition: statisticsResponse(
        oppositionItems,
        'opposition',
        null,
      ),
      yearlyByFormat: { test: testYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())

    // Career highlights strip: headline values rendered as tiles.
    const highlights = screen.getByRole('list', { name: /career highlights/i })
    expect(within(highlights).getByText('254')).toBeInTheDocument()
    expect(within(highlights).getByText('52.4')).toBeInTheDocument()
    expect(within(highlights).getByText('85')).toBeInTheDocument()

    // Batting milestones as a vertical column chart (hundreds/fifties/under 50).
    const batting = screen.getByRole('heading', { name: /batting milestones/i })
      .closest('article') as HTMLElement
    const battingChart = within(batting).getByRole('img', {
      name: /batting innings by milestone/i,
    })
    expect(battingChart).toHaveTextContent('Hundreds')
    expect(battingChart).toHaveTextContent('Fifties')
    expect(battingChart).toHaveTextContent('Under 50')
    expect(battingChart).toHaveTextContent('85')
    expect(battingChart).toHaveTextContent('146')
    // 629 innings - 85 hundreds - 146 fifties = 398 under-50 innings.
    expect(battingChart).toHaveTextContent('398')
    expect(within(batting).getByText('79.7')).toBeInTheDocument()

    // Bowling output as a lollipop chart (innings, wickets, maidens).
    const bowling = screen.getByRole('heading', { name: /bowling output/i })
      .closest('article') as HTMLElement
    const bowlingChart = within(bowling).getByRole('img', {
      name: /career bowling innings, wickets and maidens/i,
    })
    expect(bowlingChart).toHaveTextContent('Innings')
    expect(bowlingChart).toHaveTextContent('Wickets')
    expect(bowlingChart).toHaveTextContent('Maidens')
    expect(bowlingChart).toHaveTextContent('74')
    expect(bowlingChart).toHaveTextContent('9')
    expect(bowlingChart).toHaveTextContent('3')
    expect(within(bowling).getByText('107.56')).toBeInTheDocument()
    expect(within(bowling).getByText('5.87')).toBeInTheDocument()
    expect(within(bowling).getByText('109.9')).toBeInTheDocument()

    // Fielding dismissals as a donut/ring chart with a legend.
    const fielding = screen.getByRole('heading', { name: /fielding dismissals/i })
      .closest('article') as HTMLElement
    const fieldingChart = within(fielding).getByRole('img', {
      name: /fielding dismissals by type/i,
    })
    expect(fieldingChart).toHaveTextContent('369')
    expect(fieldingChart).toHaveTextContent('dismissals')
    expect(within(fielding).getByText('Catches')).toBeInTheDocument()
    expect(within(fielding).getByText('Run-outs')).toBeInTheDocument()
    expect(within(fielding).getByText('Stumpings')).toBeInTheDocument()
    expect(within(fielding).getByText('286 fielding innings recorded')).toBeInTheDocument()

    // Opposition is a ranked horizontal bar chart, not a text list.
    const opposition = screen.getByRole('heading', { name: /most runs by opposition/i })
      .closest('article') as HTMLElement
    const oppositionChart = within(opposition).getByRole('img', {
      name: /runs scored against top oppositions chart/i,
    })
    // Australia combines ODI (900) + Test (700) = 1600; super-over 9999 excluded.
    expect(oppositionChart).toHaveTextContent('Australia')
    expect(oppositionChart).toHaveTextContent('1,600 runs')
    expect(oppositionChart).not.toHaveTextContent('9,999')
    expect(opposition.querySelector('ul')).toBeNull()
  })

  it('does not plot missing insight values as zero bars', async () => {
    const partialCareer = statisticsResponse([
      makeRecord({
        format: 'all',
        matches: 10,
        batting_innings: 12,
        batting_runs: 400,
        batting_average: null,
        batting_strike_rate: null,
        batting_highest_score: 90,
        batting_hundreds: null,
        batting_fifties: 2,
        batting_fours: 20,
        batting_sixes: null,
        bowling_innings: 0,
        bowling_wickets: 0,
        fielding_catches: null,
      }),
    ])
    mockYearly({ detail: detailResponse, career: partialCareer })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const batting = screen.getByRole('heading', { name: /batting milestones/i })
      .closest('article') as HTMLElement
    const battingChart = within(batting).getByRole('img', {
      name: /batting innings by milestone/i,
    })
    // A missing hundreds count stays an em dash, never a zero-height value.
    expect(battingChart).toHaveTextContent('—')
    expect(battingChart).not.toHaveTextContent('NaN')
    // Missing average/strike rate remain em dashes in the tiles.
    expect(within(batting).getAllByText('—').length).toBeGreaterThanOrEqual(1)
  })

  it('displays verified profile metadata and derives age from date of birth', async () => {
    mockYearly({ detail: verifiedDetailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const metadata = screen.getByLabelText('Player profile metadata')
    expect(metadata).toHaveTextContent('India')
    expect(metadata).toHaveTextContent('Batter')
    expect(metadata).toHaveTextContent('Right-hand bat')
    expect(metadata).toHaveTextContent('Right-arm medium')
    expect(metadata).toHaveTextContent('Age')
    expect(screen.getByText(/en\.wikipedia\.org \(Virat Kohli\)/)).toBeInTheDocument()
    expect(screen.getByText(/Born 1988-11-05/)).toBeInTheDocument()
  })

  it('handles missing profile metadata honestly with — values', async () => {
    mockYearly({ detail: detailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(
      screen.getByText(/profile metadata unavailable for this player/i),
    ).toBeInTheDocument()
    expect(screen.getAllByText('—').length).toBeGreaterThan(0)
  })

  it('preserves navigation buttons without changing other pages', async () => {
    const onNavigate = vi.fn()
    mockYearly({ detail: detailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={onNavigate} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: /compare player/i }))
    expect(onNavigate).toHaveBeenCalledWith('Player Comparison', 'ba607b88')
    fireEvent.click(screen.getByRole('button', { name: /predict performance/i }))
    expect(onNavigate).toHaveBeenCalledWith('Performance Prediction', 'ba607b88')
  })

  it('passes the canonical player id from both profile action areas', async () => {
    const onNavigate = vi.fn()
    mockYearly({ detail: detailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={onNavigate} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    // Continue analysis card actions.
    fireEvent.click(screen.getByRole('button', { name: /open player comparison/i }))
    expect(onNavigate).toHaveBeenCalledWith('Player Comparison', 'ba607b88')
    fireEvent.click(screen.getByRole('button', { name: /explore performance prediction/i }))
    expect(onNavigate).toHaveBeenCalledWith('Performance Prediction', 'ba607b88')
  })

  // -------------------------------------------------------------------------
  // Verified player photo and initials fallback
  // -------------------------------------------------------------------------

  it('renders the verified photo over the initials avatar and shows a photo credit', async () => {
    mockYearly({ detail: photoDetailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const photo = screen.getByTestId('player-avatar-photo') as HTMLImageElement
    expect(photo).toHaveAttribute('src', PHOTO_URL)
    expect(photo).toHaveAttribute('alt', 'Photograph of V Kohli')
    expect(photo).toHaveClass('object-cover')
    // The initials tile remains underneath so nothing shifts on load/failure.
    const avatar = screen.getByTestId('player-avatar')
    expect(avatar).toHaveClass('size-14')
    expect(within(avatar).getByTestId('player-avatar-fallback')).toBeInTheDocument()

    const credit = screen.getByTestId('player-photo-credit')
    const link = within(credit).getByRole('link', { name: /photo credit/i })
    expect(link).toHaveAttribute('href', PHOTO_SOURCE_URL)
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  })

  it('shows the initials avatar when photo_url is null', async () => {
    mockYearly({ detail: verifiedDetailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(screen.queryByTestId('player-avatar-photo')).not.toBeInTheDocument()
    expect(screen.queryByTestId('player-photo-credit')).not.toBeInTheDocument()
    expect(screen.getByTestId('player-avatar-fallback')).toBeInTheDocument()
  })

  it('shows the initials avatar for an invalid or foreign photo URL', async () => {
    mockYearly({
      detail: { ...photoDetailResponse, photo_url: 'https://evil.example.com/p.jpg' },
      career: careerResponse,
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(screen.queryByTestId('player-avatar-photo')).not.toBeInTheDocument()
    expect(screen.getByTestId('player-avatar-fallback')).toBeInTheDocument()
  })

  it('falls back to the initials avatar when the photo fails to load', async () => {
    mockYearly({ detail: photoDetailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    const photo = screen.getByTestId('player-avatar-photo')
    fireEvent.error(photo)

    expect(screen.queryByTestId('player-avatar-photo')).not.toBeInTheDocument()
    expect(screen.queryByTestId('player-photo-credit')).not.toBeInTheDocument()
    expect(screen.getByTestId('player-avatar-fallback')).toBeInTheDocument()
  })

  it('keeps the existing profile sections and metadata when a photo is present', async () => {
    mockYearly({ detail: photoDetailResponse, career: careerResponse })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    expect(screen.getByLabelText('Player profile metadata')).toHaveTextContent('India')
    expect(screen.getByText(/en\.wikipedia\.org \(Virat Kohli\)/)).toBeInTheDocument()
    const careerStats = screen.getByLabelText('Career statistics')
    expect(within(careerStats).getByText('28,266')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /compare player/i })).toBeInTheDocument()
  })

  it('keeps the selected format when the user changes chart metrics', async () => {
    mockYearly({
      detail: detailResponse,
      career: careerResponse,
      yearlyByFormat: { odi: odiYearlyItems },
    })

    render(<PlayerProfilePage playerId="ba607b88" onNavigate={vi.fn()} />)

    await waitFor(() => expect(screen.getByText('V Kohli')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))
    await screen.findByRole('img', { name: /real odi average trend/i })

    fireEvent.click(
      within(screen.getByRole('group', { name: /batting chart metric/i })).getByRole(
        'button',
        { name: 'Runs' },
      ),
    )
    expect(
      await screen.findByRole('img', { name: /real odi runs trend/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'ODI' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })
})
