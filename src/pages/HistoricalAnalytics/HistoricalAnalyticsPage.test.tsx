import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import {
  getDismissalAnalytics,
  getHistoricalTrends,
} from '../../services/historicalAnalytics'
import { getPlayerDirectory } from '../../services/players'
import type {
  DismissalAnalyticsResponse,
  HistoricalCoverage,
  HistoricalTrendPoint,
  HistoricalTrendsResponse,
} from '../../types/api'
import HistoricalAnalyticsPage from './HistoricalAnalyticsPage'

vi.mock('../../services/historicalAnalytics', () => ({
  getHistoricalTrends: vi.fn(),
  getDismissalAnalytics: vi.fn(),
}))
vi.mock('../../services/players', () => ({
  getPlayerDirectory: vi.fn(),
}))

const mockedTrends = vi.mocked(getHistoricalTrends)
const mockedDismissals = vi.mocked(getDismissalAnalytics)
const mockedDirectory = vi.mocked(getPlayerDirectory)

const ALL_KINDS = [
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

const BOWLER_CREDITED = new Set([
  'bowled',
  'caught',
  'caught and bowled',
  'hit wicket',
  'lbw',
  'stumped',
])

function makeCoverage(overrides: Partial<HistoricalCoverage> = {}): HistoricalCoverage {
  return {
    coverage_start_year: 2001,
    coverage_end_year: 2026,
    first_year: 2024,
    last_year: 2025,
    as_of: '2026-12-02',
    coverage_end_partial: true,
    partial_years: [2026],
    ...overrides,
  }
}

function makePoint(
  overrides: Partial<HistoricalTrendPoint> = {},
): HistoricalTrendPoint {
  return {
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
    ...overrides,
  }
}

function makeTrends(
  points: HistoricalTrendPoint[] = [
    makePoint({ year: 2024 }),
    makePoint({ year: 2025, matches: 130, runs: 48000, wickets: 3300 }),
  ],
  coverage: HistoricalCoverage = makeCoverage(),
): HistoricalTrendsResponse {
  return {
    filters: { format: 'all', start_year: null, end_year: null },
    coverage,
    points,
  }
}

function makeDismissals(
  overrides: Partial<DismissalAnalyticsResponse> = {},
): DismissalAnalyticsResponse {
  const items = ALL_KINDS.map((kind, index) => ({
    kind,
    count: index === 0 ? 60 : index === 1 ? 40 : 0,
    share: index === 0 ? 0.6 : index === 1 ? 0.4 : 0,
    bowler_credited: BOWLER_CREDITED.has(kind),
  }))
  return {
    filters: { format: 'all', start_year: null, end_year: null },
    coverage: makeCoverage(),
    items,
    total_dismissals: 100,
    ...overrides,
  }
}

function setupMocks() {
  mockedTrends.mockImplementation(async () =>
    makeTrends(undefined, makeCoverage({ first_year: 2024, last_year: 2026 })),
  )
  mockedDismissals.mockResolvedValue(makeDismissals())
}

function renderPage() {
  return render(<HistoricalAnalyticsPage onNavigate={vi.fn()} />)
}

beforeEach(() => {
  vi.clearAllMocks()
  setupMocks()
})

describe('HistoricalAnalyticsPage', () => {
  it('shows loading placeholders instead of fabricated values before responses resolve', () => {
    mockedTrends.mockReturnValue(new Promise(() => undefined))
    mockedDismissals.mockReturnValue(new Promise(() => undefined))

    renderPage()

    expect(screen.getAllByRole('status').length).toBeGreaterThanOrEqual(3)
    expect(screen.queryByText(/28,266/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Illustrative/i)).not.toBeInTheDocument()
  })

  it('renders real trend and dismissal data on first load', async () => {
    renderPage()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Scoring evolution across years' }),
      ).toBeInTheDocument(),
    )
    // Year axis renders the returned chronological years.
    await waitFor(() => {
      expect(screen.getAllByText('2024').length).toBeGreaterThan(0)
      expect(screen.getAllByText('2025').length).toBeGreaterThan(0)
    })
    // Coverage card reports 2001–2026 with 2026 flagged partial.
    expect(screen.getAllByText(/2001 – 2026 \(partial\)/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/2026.*partial/i).length).toBeGreaterThan(0)

    // Trends chart labels the returned years.
    const chart = screen.getByRole('img', {
      name: /Yearly historical trend for/i,
    })
    expect(chart).toHaveTextContent('2024')
    expect(chart).toHaveTextContent('2025')
  })

  it('does not render player leaderboards or request the player directory', async () => {
    renderPage()

    await waitFor(() =>
      expect(screen.getByText('Dismissal distribution')).toBeInTheDocument(),
    )
    expect(screen.queryByText(/Player leaderboards/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Batting leaders/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Bowling leaders/i)).not.toBeInTheDocument()
    expect(mockedDirectory).not.toHaveBeenCalled()
  })

  it('renders all 14 dismissal kinds with counts, shares and bowler-credited labels', async () => {
    renderPage()

    await waitFor(() =>
      expect(screen.getByText('Dismissal distribution')).toBeInTheDocument(),
    )
    const dismissalCard = screen
      .getByText('Dismissal distribution')
      .closest('section') as HTMLElement

    for (const kind of ALL_KINDS) {
      const label = kind.charAt(0).toUpperCase() + kind.slice(1)
      expect(within(dismissalCard).getByText(label)).toBeInTheDocument()
    }
    expect(within(dismissalCard).getAllByTitle('Bowler-credited dismissal')).toHaveLength(6)
    expect(within(dismissalCard).getAllByTitle('Not credited to the bowler')).toHaveLength(8)
    expect(within(dismissalCard).getByText('60.0%')).toBeInTheDocument()
    expect(within(dismissalCard).getByText('40.0%')).toBeInTheDocument()
    expect(within(dismissalCard).getByText(/Total dismissals: 100/)).toBeInTheDocument()
  })

  it('requests trends and dismissals with the shared default format', async () => {
    renderPage()

    await waitFor(() => expect(mockedTrends).toHaveBeenCalled())
    await waitFor(() => expect(mockedDismissals).toHaveBeenCalled())

    expect(mockedTrends).toHaveBeenCalledWith(
      expect.objectContaining({ format: 'all' }),
    )
    expect(mockedDismissals).toHaveBeenCalledWith(
      expect.objectContaining({ format: 'all' }),
    )
  })

  it.each([
    ['Test', 'test'],
    ['ODI', 'odi'],
    ['T20I', 't20i'],
    ['All Formats', 'all'],
  ])('refetches both sections when %s is selected', async (label, value) => {
    renderPage()
    await waitFor(() => expect(mockedDismissals).toHaveBeenCalled())

    fireEvent.click(screen.getByRole('button', { name: label }))

    await waitFor(() =>
      expect(mockedTrends).toHaveBeenLastCalledWith(
        expect.objectContaining({ format: value }),
      ),
    )
    expect(mockedDismissals).toHaveBeenLastCalledWith(
      expect.objectContaining({ format: value }),
    )
  })

  it('refetches trends and dismissals when the year range changes', async () => {
    renderPage()
    await waitFor(() => expect(mockedDismissals).toHaveBeenCalled())

    fireEvent.change(screen.getByLabelText('Start year'), { target: { value: '2015' } })
    fireEvent.change(screen.getByLabelText('End year'), { target: { value: '2020' } })

    await waitFor(() =>
      expect(mockedTrends).toHaveBeenLastCalledWith({
        format: 'all',
        start_year: 2015,
        end_year: 2020,
      }),
    )
    expect(mockedDismissals).toHaveBeenLastCalledWith({
      format: 'all',
      start_year: 2015,
      end_year: 2020,
    })
  })

  it('validates a reversed year range without issuing invalid requests', async () => {
    renderPage()
    await waitFor(() => expect(mockedDismissals).toHaveBeenCalled())
    const trendsCalls = mockedTrends.mock.calls.length

    fireEvent.change(screen.getByLabelText('Start year'), { target: { value: '2022' } })
    // A single valid bound still triggers one request; once the range is
    // reversed, no further request is sent.
    await waitFor(() => expect(mockedTrends.mock.calls.length).toBe(trendsCalls + 1))
    const callsBeforeReverse = mockedTrends.mock.calls.length

    fireEvent.change(screen.getByLabelText('End year'), { target: { value: '2010' } })

    expect(
      (await screen.findAllByRole('alert')).every((alert) =>
        /Start year must be on or before end year/i.test(alert.textContent ?? ''),
      ),
    ).toBe(true)
    expect(mockedTrends.mock.calls.length).toBe(callsBeforeReverse)
    expect(mockedTrends).not.toHaveBeenCalledWith(
      expect.objectContaining({ start_year: 2022, end_year: 2010 }),
    )
  })

  it('renders null metrics as dashes rather than zero', async () => {
    mockedTrends.mockResolvedValue(
      makeTrends(
        [
          makePoint({
            year: 2026,
            matches: 40,
            runs: null,
            wickets: null,
            batting_average: null,
            batting_strike_rate: null,
            bowling_average: null,
            bowling_economy_rate: null,
            bowling_strike_rate: null,
            partial: true,
          }),
        ],
        makeCoverage({ first_year: 2026, last_year: 2026 }),
      ),
    )

    renderPage()

    await waitFor(() =>
      expect(screen.getAllByText(/2026 \(partial\)/i).length).toBeGreaterThan(0),
    )
    const volumeCard = screen
      .getByText('Yearly volume')
      .closest('section') as HTMLElement
    const volumeBody = within(volumeCard)
    // Runs and wickets show dashes rather than zero.
    expect(volumeBody.getAllByText('—').length).toBeGreaterThanOrEqual(2)
    expect(volumeBody.getByText('40')).toBeInTheDocument()
  })

  it('renders an empty state when the trends endpoint returns no points', async () => {
    mockedTrends.mockResolvedValue(
      makeTrends([], makeCoverage({ first_year: null, last_year: null })),
    )

    renderPage()

    expect(
      await screen.findByText(
        /No historical points are available for this format and year range/i,
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/No yearly totals are available for this selection/i),
    ).toBeInTheDocument()
  })

  it('renders an empty dismissal state when total dismissals is zero', async () => {
    mockedDismissals.mockResolvedValue(
      makeDismissals({
        total_dismissals: 0,
        items: ALL_KINDS.map((kind) => ({
          kind,
          count: 0,
          share: null,
          bowler_credited: BOWLER_CREDITED.has(kind),
        })),
      }),
    )

    renderPage()

    expect(
      await screen.findByText(/No dismissals are available for this selection/i),
    ).toBeInTheDocument()
  })

  it('isolates a dismissal failure so the trends chart stays visible and retries only dismissals', async () => {
    mockedDismissals
      .mockRejectedValueOnce(new ApiError(503, 'Historical analytics data unavailable'))
      .mockResolvedValueOnce(makeDismissals())

    renderPage()

    const chart = await screen.findByRole('img', {
      name: /Yearly historical trend for/i,
    })
    expect(chart).toBeInTheDocument()

    const alerts = await screen.findAllByRole('alert')
    expect(
      alerts.some((alert) =>
        /dismissal distribution.*temporarily unavailable/i.test(alert.textContent ?? ''),
      ),
    ).toBe(true)

    const dismissalsCard = screen
      .getByText('Dismissal distribution')
      .closest('section') as HTMLElement
    fireEvent.click(within(dismissalsCard).getByRole('button', { name: /^retry$/i }))

    await waitFor(() =>
      expect(within(dismissalsCard).getByText('60.0%')).toBeInTheDocument(),
    )
    expect(mockedDismissals).toHaveBeenCalledTimes(2)
    expect(mockedTrends).toHaveBeenCalledTimes(1)
  })

  it('isolates a trends failure so dismissals stay visible and retries trends', async () => {
    mockedTrends
      .mockRejectedValueOnce(new NetworkError(new Error('connect ECONNREFUSED')))
      .mockResolvedValueOnce(makeTrends())

    renderPage()

    expect(
      await screen.findByText(/Could not load historical trends/i),
    ).toBeInTheDocument()
    expect(screen.getAllByText('60.0%').length).toBeGreaterThan(0)

    const trendCard = screen
      .getByText('Scoring evolution across years')
      .closest('section') as HTMLElement
    fireEvent.click(within(trendCard).getByRole('button', { name: /^retry$/i }))

    await waitFor(() =>
      expect(
        screen.getByRole('img', { name: /Yearly historical trend for/i }),
      ).toBeInTheDocument(),
    )
    expect(mockedTrends).toHaveBeenCalledTimes(2)
    expect(mockedDismissals).toHaveBeenCalledTimes(1)
  })

  it('ignores a stale trends response that resolves after a newer format selection', async () => {
    let resolveStale!: (response: HistoricalTrendsResponse) => void
    const stalePromise = new Promise<HistoricalTrendsResponse>((resolve) => {
      resolveStale = resolve
    })
    mockedTrends.mockImplementation((query = {}) => {
      if (query.format === 'test') return stalePromise
      if (query.format === 'odi') {
        return Promise.resolve(
          makeTrends([
            makePoint({
              year: 2019,
              format: 'odi',
              matches: 77,
              runs: 11111,
            }),
          ]),
        )
      }
      return Promise.resolve(makeTrends())
    })

    renderPage()
    await waitFor(() =>
      expect(mockedTrends).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'all' }),
      ),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Test' }))
    await waitFor(() =>
      expect(mockedTrends).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'test' }),
      ),
    )
    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))

    await waitFor(() =>
      expect(screen.getAllByText('2019').length).toBeGreaterThan(0),
    )

    resolveStale(
      makeTrends([
        makePoint({
          year: 1988,
          format: 'test',
          matches: 999,
          runs: 22222,
        }),
      ]),
    )

    await waitFor(() =>
      expect(screen.queryByText('1988')).not.toBeInTheDocument(),
    )
    expect(screen.getAllByText('2019').length).toBeGreaterThan(0)
  })

  it('navigates to the Player Explorer through the directory call to action', async () => {
    const onNavigate = vi.fn()
    render(<HistoricalAnalyticsPage onNavigate={onNavigate} />)

    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: /Open Player Explorer/i }),
      ).toBeInTheDocument(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Open Player Explorer/i }))

    expect(onNavigate).toHaveBeenCalledWith('Player Explorer')
  })

  it('removes the non-functional Reset years button while keeping both year inputs', async () => {
    renderPage()
    await waitFor(() => expect(mockedTrends).toHaveBeenCalled())

    expect(screen.queryByRole('button', { name: /reset years/i })).not.toBeInTheDocument()
    expect(screen.getByLabelText('Start year')).toBeInTheDocument()
    expect(screen.getByLabelText('End year')).toBeInTheDocument()
  })

  function trendCard() {
    return screen
      .getByText('Scoring evolution across years')
      .closest('section') as HTMLElement
  }

  it('shows batting metrics by default and renders their actual values in tooltips', async () => {
    renderPage()

    const card = await screen.findByText('Scoring evolution across years').then(
      (heading) => heading.closest('section') as HTMLElement,
    )
    const discipline = within(card).getByRole('group', { name: 'Metric discipline' })
    expect(within(discipline).getByRole('button', { name: 'Batting' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    const metrics = within(card).getByRole('group', { name: 'Trend metric' })
    expect(within(metrics).getByRole('button', { name: 'Runs' })).toBeInTheDocument()
    expect(within(metrics).getByRole('button', { name: 'Batting Avg' })).toBeInTheDocument()
    expect(within(metrics).getByRole('button', { name: 'Batting SR' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )

    const chart = within(card).getByRole('img', {
      name: 'Yearly historical trend for Batting strike rate',
    })
    expect(chart).toHaveTextContent('2024 · Batting strike rate: 72.4')
    expect(chart).toHaveTextContent('2025 · Batting strike rate: 72.4')
  })

  it.each([
    ['Wickets', 'Wickets', '2024 · Wickets: 3,200', 'Yearly historical trend for Wickets'],
    [
      'Bowling Avg',
      'Bowling average',
      '2024 · Bowling average: 28.9',
      'Yearly historical trend for Bowling average',
    ],
    [
      'Bowling Econ',
      'Bowling economy rate',
      '2024 · Bowling economy rate: 5.12',
      'Yearly historical trend for Bowling economy rate',
    ],
    [
      'Bowling SR',
      'Bowling strike rate',
      '2024 · Bowling strike rate: 33.8',
      'Yearly historical trend for Bowling strike rate',
    ],
  ])(
    'switches to the %s bowling metric and plots the API value',
    async (buttonName, _metricName, tooltip, chartLabel) => {
      renderPage()
      await waitFor(() =>
        expect(screen.getByRole('img', { name: /Yearly historical trend for/i })).toBeInTheDocument(),
      )

      const card = trendCard()
      fireEvent.click(within(card).getByRole('button', { name: 'Bowling' }))
      fireEvent.click(within(card).getByRole('button', { name: buttonName }))

      const chart = within(card).getByRole('img', { name: chartLabel })
      expect(chart).toHaveTextContent(tooltip)
    },
  )

  it('shows a gap instead of zero when the selected bowling metric is null', async () => {
    mockedTrends.mockResolvedValue(
      makeTrends(
        [
          makePoint({ year: 2025 }),
          makePoint({
            year: 2026,
            bowling_economy_rate: null,
            bowling_average: null,
            bowling_strike_rate: null,
            partial: true,
          }),
        ],
        makeCoverage({ first_year: 2025, last_year: 2026 }),
      ),
    )

    renderPage()
    await waitFor(() =>
      expect(screen.getByRole('img', { name: /Yearly historical trend for/i })).toBeInTheDocument(),
    )

    const card = trendCard()
    fireEvent.click(within(card).getByRole('button', { name: 'Bowling' }))
    fireEvent.click(within(card).getByRole('button', { name: 'Bowling Econ' }))

    const chart = within(card).getByRole('img', {
      name: 'Yearly historical trend for Bowling economy rate',
    })
    // Only the defined 2025 point is plotted; the null 2026 value is not zero.
    expect(within(chart).queryByText(/2026.*Bowling economy rate/)).not.toBeInTheDocument()
    expect(chart).toHaveTextContent('2025 · Bowling economy rate: 5.12')
    expect(chart).toHaveTextContent('2026*')
    expect(within(card).getByText(/1 year has no bowling economy rate value/i)).toBeInTheDocument()
    expect(within(card).getByText(/never plotted as zero/i)).toBeInTheDocument()
    expect(within(card).getByText(/Partial year/i)).toBeInTheDocument()
  })

  it('refetches and re-renders the selected metric when the format changes', async () => {
    mockedTrends.mockImplementation(async (query = {}) => {
      if (query.format === 'odi') {
        return makeTrends(
          [
            makePoint({
              year: 2024,
              format: 'odi',
              wickets: 1500,
              bowling_average: 24.5,
              bowling_economy_rate: 4.9,
              bowling_strike_rate: 30.2,
            }),
          ],
          makeCoverage({ first_year: 2024, last_year: 2024, partial_years: [] }),
        )
      }
      return makeTrends()
    })

    renderPage()
    await waitFor(() =>
      expect(screen.getByRole('img', { name: /Yearly historical trend for/i })).toBeInTheDocument(),
    )

    const card = trendCard()
    fireEvent.click(within(card).getByRole('button', { name: 'Bowling' }))
    fireEvent.click(within(card).getByRole('button', { name: 'Wickets' }))
    expect(
      within(card).getByRole('img', { name: 'Yearly historical trend for Wickets' }),
    ).toHaveTextContent('2024 · Wickets: 3,200')

    fireEvent.click(screen.getByRole('button', { name: 'ODI' }))

    await waitFor(() =>
      expect(mockedTrends).toHaveBeenLastCalledWith(
        expect.objectContaining({ format: 'odi' }),
      ),
    )
    await waitFor(() =>
      expect(
        within(trendCard()).getByRole('img', { name: 'Yearly historical trend for Wickets' }),
      ).toHaveTextContent('2024 · Wickets: 1,500'),
    )
  })
})
