import {
  ArrowLeftRight,
  ArrowRight,
  ChartNoAxesCombined,
  Sparkles,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type {
  PlayerResponse,
  PlayerStatisticsRecord,
} from '../../types/api'
import { getPlayerDetail, getPlayerStatistics } from '../../services/players'
import { calculateAge } from '../PlayerExplorer/playerIdentity'
import PlayerTrendChart from './components/PlayerTrendChart'
import {
  ColumnChart,
  DonutChart,
  DonutLegend,
  HorizontalBarChart,
  LollipopChart,
  type ColumnDatum,
  type DonutSegment,
  type InsightBar,
} from './components/ProfileInsightCharts'
import {
  battingMetrics,
  bowlingMetrics,
  buildBattingTrend,
  buildBowlingTrend,
  findStatisticsRecord,
  formatKeyByProfile,
  groupYearlyTotals,
  profileFormats,
  type BattingMetric,
  type BowlingMetric,
  type ProfileFormat,
} from './profileData'

type LoadStatus = 'idle' | 'loading' | 'success' | 'error'
interface Resource<T> {
  data: T | null
  status: LoadStatus
  error: unknown
}

interface FormatStatisticsResource {
  key: string
  items: PlayerStatisticsRecord[]
  error: unknown
}

interface PlayerProfilePageProps {
  playerId: string
  onNavigate: (page: string) => void
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    if (error.name === 'ApiError') {
      const apiError = error as { status?: number }
      if (apiError.status === 404) {
        return 'This player could not be found.'
      }
      if (apiError.status === 503) {
        return 'Player data is temporarily unavailable. Please try again.'
      }
      return `Could not load player data (HTTP ${apiError.status}).`
    }
    if (error.name === 'NetworkError') {
      return 'Network error. Check your connection and try again.'
    }
    if (error.name === 'TimeoutError') {
      return 'The request timed out. Please try again.'
    }
    return error.message || 'Could not load player data. Please try again.'
  }
  return 'Could not load player data. Please try again.'
}

function formatNumber(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString('en-US')
}

function formatDecimal(
  value: number | null | undefined,
  digits = 1,
): string {
  return value == null ? '—' : value.toFixed(digits)
}

function formatHighestScore(value: number | null | undefined): string {
  return value == null ? '—' : String(value)
}

function describeGraphError(error: unknown): string {
  if (error instanceof Error) {
    if (error.name === 'ApiError') {
      const status = (error as { status?: number }).status
      if (status === 404) {
        return 'No graph statistics are available for this player.'
      }
      if (status === 503) {
        return 'Graph statistics are temporarily unavailable. Please try again.'
      }
      return `Could not load graph statistics (HTTP ${status}).`
    }
    if (error.name === 'NetworkError') {
      return 'Network error while loading graph statistics. Check your connection and try again.'
    }
    if (error.name === 'TimeoutError') {
      return 'Graph statistics request timed out. Please try again.'
    }
  }
  return 'Could not load graph statistics. Please try again.'
}

function statsKey(playerId: string, format: ProfileFormat): string {
  return `${playerId}:${formatKeyByProfile[format]}`
}

function PlayerProfilePage({ playerId, onNavigate }: PlayerProfilePageProps) {
  const [retryToken, setRetryToken] = useState(0)
  const [detail, setDetail] = useState<Resource<PlayerResponse>>({
    data: null,
    status: 'loading',
    error: null,
  })
  const [allCareer, setAllCareer] = useState<
    Resource<PlayerStatisticsRecord[]>
  >({
    data: null,
    status: 'loading',
    error: null,
  })
  const [formatStatistics, setFormatStatistics] = useState<
    FormatStatisticsResource | null
  >(null)
  const [opposition, setOpposition] = useState<
    Resource<PlayerStatisticsRecord[]>
  >({
    data: null,
    status: 'loading',
    error: null,
  })

  const [format, setFormat] = useState<ProfileFormat>('Test')
  const [battingMetric, setBattingMetric] = useState<BattingMetric>('Average')
  const [bowlingMetric, setBowlingMetric] = useState<BowlingMetric>('Wickets')
  const formatRequestId = useRef(0)

  useEffect(() => {
    let cancelled = false

    async function load() {
      setDetail((prev) => ({ ...prev, status: 'loading' }))
      setAllCareer((prev) => ({ ...prev, status: 'loading' }))
      setOpposition((prev) => ({ ...prev, status: 'loading' }))

      const toResult = <T,>(promise: Promise<T>) =>
        promise.then(
          (data) => ({ data, status: 'success' as const, error: null as unknown }),
          (error) => ({
            data: null,
            status: 'error' as const,
            error,
          }),
        )

      const detailPromise = toResult(getPlayerDetail(playerId))
      const careerPromise = toResult(
        getPlayerStatistics(playerId, { scope: 'career', format: null }),
      )
      const oppositionPromise = toResult(
        getPlayerStatistics(playerId, { scope: 'opposition', format: null }),
      )

      const [
        detailResult,
        careerResult,
        oppositionResult,
      ] = await Promise.all([
        detailPromise,
        careerPromise,
        oppositionPromise,
      ])

      if (cancelled) return

      setDetail(detailResult)
      setAllCareer({
        data: careerResult.data?.items ?? null,
        status: careerResult.status,
        error: careerResult.error,
      })
      setOpposition({
        data: oppositionResult.data?.items ?? null,
        status: oppositionResult.status,
        error: oppositionResult.error,
      })
    }

    load()

    return () => {
      cancelled = true
    }
  }, [playerId, retryToken])

  // Fetch the yearly statistics for the graph section whenever the format
  // changes. The yearly endpoint accepts a format filter, so one request per
  // format returns only that format's rows. Responses are tagged with the
  // requested player/format key and a monotonic request id so an older, slower
  // response can never overwrite the graph data for a newer format selection.
  // Loading is derived from the key being absent rather than set synchronously.
  useEffect(() => {
    let cancelled = false
    formatRequestId.current += 1
    const requestId = formatRequestId.current
    const requestKey = statsKey(playerId, format)

    getPlayerStatistics(playerId, {
      scope: 'yearly',
      format: formatKeyByProfile[format],
    }).then(
      (response) => {
        if (cancelled || requestId !== formatRequestId.current) return
        setFormatStatistics({
          key: requestKey,
          items: response.items,
          error: null,
        })
      },
      (error) => {
        if (cancelled || requestId !== formatRequestId.current) return
        setFormatStatistics({ key: requestKey, items: [], error })
      },
    )

    return () => {
      cancelled = true
    }
  }, [playerId, format, retryToken])

  const retry = () => {
    setRetryToken((token) => token + 1)
  }

  const player = detail.data
  const allCareerRecords = allCareer.data ?? []
  const allOppositionRecords = opposition.data ?? []

  const unknownPlayer =
    detail.status === 'error' &&
    detail.error instanceof Error &&
    (detail.error as { status?: number }).status === 404

  const careerError = allCareer.status === 'error' ? allCareer.error : null
  const oppositionError =
    opposition.status === 'error' ? opposition.error : null

  const isLoading =
    detail.status === 'loading' ||
    allCareer.status === 'loading' ||
    opposition.status === 'loading'

  const formatKey = formatKeyByProfile[format]

  const name = player?.source_names[0] ?? playerId
  const sourceNames = player?.source_names ?? []
  const country = player?.country ?? null
  const dateOfBirth = player?.date_of_birth ?? null
  const age = calculateAge(dateOfBirth)
  const playingRole = player?.playing_role ?? null
  const battingStyle = player?.batting_style ?? null
  const bowlingStyle = player?.bowling_style ?? null
  const profileVerified = Boolean(player?.profile_source)
  const profileSourceId = player?.profile_source_id ?? null

  const initials = name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)

  // Career statistics: the unfiltered record (``format: 'all'``). Super-over
  // records are excluded. The format selector below only affects the graphs.
  const overallRecord = findStatisticsRecord(allCareerRecords, 'all')

  const matches = overallRecord?.matches ?? null
  const runs = overallRecord?.batting_runs ?? null
  const average = overallRecord?.batting_average ?? null
  const strikeRate = overallRecord?.batting_strike_rate ?? null
  const centuries = overallRecord?.batting_hundreds ?? null
  const highestScore = overallRecord?.batting_highest_score ?? null
  const wickets = overallRecord?.bowling_wickets ?? null
  const economy = overallRecord?.bowling_economy_rate ?? null

  // Batting / bowling / fielding insights from the same career record.
  const battingInnings = overallRecord?.batting_innings ?? null
  const fifties = overallRecord?.batting_fifties ?? null
  const fours = overallRecord?.batting_fours ?? null
  const sixes = overallRecord?.batting_sixes ?? null
  const bowlingInnings = overallRecord?.bowling_innings ?? null
  const bowlingLegalBalls = overallRecord?.bowling_legal_balls ?? null
  const bowlingRunsConceded = overallRecord?.bowling_runs_conceded ?? null
  const bowlingAverage = overallRecord?.bowling_average ?? null
  const bowlingStrikeRate = overallRecord?.bowling_strike_rate ?? null
  const fieldingInnings = overallRecord?.fielding_innings ?? null
  const fieldingCatches = overallRecord?.fielding_catches ?? null
  const fieldingRunOuts = overallRecord?.fielding_run_outs ?? null
  const fieldingStumpings = overallRecord?.fielding_stumpings ?? null

  // Opposition endpoint returns per-format rows (no 'all' roll-up). Combine
  // each opposition's non-super-over rows across formats, summing only
  // non-null values, so runs from all formats are represented once.
  const oppositionTotals = new Map<
    string,
    { matches: number | null; runs: number | null }
  >()
  for (const item of allOppositionRecords) {
    if (item.super_over !== false || item.opposition == null) continue
    const add = (left: number | null, right: number | null) =>
      left == null && right == null ? null : (left ?? 0) + (right ?? 0)
    const current = oppositionTotals.get(item.opposition) ?? {
      matches: null,
      runs: null,
    }
    current.matches = add(current.matches, item.matches)
    current.runs = add(current.runs, item.batting_runs)
    oppositionTotals.set(item.opposition, current)
  }
  const topOpposition = [...oppositionTotals.entries()]
    .map(([opposition, totals]) => ({ opposition, ...totals }))
    .filter((item) => (item.matches ?? 0) > 0 && item.runs != null)
    .sort((left, right) => (right.runs ?? 0) - (left.runs ?? 0))
    .slice(0, 5)

  // Graph data: the yearly statistics for the selected format. Super-over
  // records are excluded. The graphs stay on the selected format until the
  // profile (player) changes.
  const graphLoading =
    formatStatistics == null ||
    formatStatistics.key !== statsKey(playerId, format)
  const yearlyTotals = groupYearlyTotals(
    graphLoading ? null : formatStatistics.items,
    formatKey,
  )
  const battingTrend = buildBattingTrend(yearlyTotals)
  const bowlingTrend = buildBowlingTrend(yearlyTotals)
  const graphEmpty = !graphLoading && battingTrend.length === 0
  const graphError = graphLoading ? null : formatStatistics.error

  const detailStatusMessage =
    detail.status === 'loading' ? 'Loading player profile...' : ''
  const statsStatusMessage =
    allCareer.status === 'loading' || opposition.status === 'loading'
      ? 'Loading statistics...'
      : ''

  if (unknownPlayer) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-col items-center gap-3 rounded-panel border border-border-subtle bg-white p-6 text-center">
        <h2 className="font-heading text-title font-semibold text-ink">
          Unknown player
        </h2>
        <p className="text-caption text-muted">
          No player exists with the identifier {playerId}.
        </p>
        <button
          type="button"
          onClick={() => onNavigate('Player Explorer')}
          className="control inline-flex h-9 items-center rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Back to Player Explorer
        </button>
      </div>
    )
  }

  if (isLoading && !player) {
    return (
      <div className="mx-auto flex w-full max-w-[90rem] flex-col items-center justify-center gap-2 p-8 text-center">
        <p className="text-caption font-medium text-ink">{detailStatusMessage}</p>
        {statsStatusMessage && (
          <p className="text-micro text-muted">{statsStatusMessage}</p>
        )}
      </div>
    )
  }

  if (detail.status === 'error' && !player && !unknownPlayer) {
    return (
      <div className="mx-auto flex w-full max-w-[90rem] flex-col items-center gap-3 p-8 text-center">
        <p className="text-caption font-semibold text-ink">
          Could not load player profile
        </p>
        <p className="max-w-xl text-caption text-muted">
          {getErrorMessage(detail.error)}
        </p>
        <button
          type="button"
          onClick={retry}
          className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Retry
        </button>
      </div>
    )
  }

  const careerCards = [
    {
      label: 'Matches',
      value: formatNumber(matches),
      detail: 'International matches',
    },
    {
      label: 'Runs',
      value: formatNumber(runs),
      detail: 'Career batting runs',
    },
    {
      label: 'Batting Average',
      value: formatDecimal(average),
      detail: 'Runs per dismissal',
    },
    {
      label: 'Strike Rate',
      value: formatDecimal(strikeRate),
      detail: 'Runs per 100 balls',
    },
    {
      label: 'Centuries',
      value: formatNumber(centuries),
      detail: '100+ run innings',
    },
    {
      label: 'Highest Score',
      value: formatHighestScore(highestScore),
      detail: 'Best single innings',
    },
  ]

  const hasBattingInsights =
    battingInnings != null ||
    runs != null ||
    average != null ||
    strikeRate != null ||
    highestScore != null ||
    centuries != null ||
    fifties != null ||
    fours != null ||
    sixes != null

  // Batting milestone mix: a partition of batting innings into 100+, 50-99
  // and sub-50 innings. Only computed when runs have been recorded; an
  // under-50 count is innings minus the century and fifty innings, never
  // negative.
  const battingMilestones: ColumnDatum[] = [
    {
      label: 'Hundreds',
      value: centuries,
      display: formatNumber(centuries),
      color: 'var(--color-forest)',
    },
    {
      label: 'Fifties',
      value: fifties,
      display: formatNumber(fifties),
      color: 'var(--color-bronze)',
    },
  ]
  if (
    battingInnings != null &&
    (centuries != null || fifties != null) &&
    battingInnings >= 0
  ) {
    const milestoneInnings = (centuries ?? 0) + (fifties ?? 0)
    const otherInnings = Math.max(battingInnings - milestoneInnings, 0)
    battingMilestones.push({
      label: 'Under 50',
      value: otherInnings,
      display: formatNumber(otherInnings),
      color: 'var(--color-sage)',
    })
  }

  const hasBowlingInsights =
    bowlingInnings != null ||
    wickets != null ||
    bowlingAverage != null ||
    economy != null ||
    bowlingStrikeRate != null ||
    bowlingRunsConceded != null ||
    bowlingLegalBalls != null

  const bowlingBars: InsightBar[] = [
    ['Innings', bowlingInnings, formatNumber(bowlingInnings)],
    ['Wickets', wickets, formatNumber(wickets)],
    ['Maidens', overallRecord?.bowling_maidens ?? null, formatNumber(overallRecord?.bowling_maidens ?? null)],
  ].map(([label, value, display]) => ({
    label: String(label),
    value: typeof value === 'number' ? value : null,
    display: String(display),
  }))

  const hasFieldingInsights =
    fieldingInnings != null ||
    fieldingCatches != null ||
    fieldingRunOuts != null ||
    fieldingStumpings != null

  // Fielding dismissals form a composition of one total (catches + run-outs +
  // stumpings = recorded dismissals), so a ring chart is the right form.
  const fieldingSegments: DonutSegment[] = [
    {
      label: 'Catches',
      value: fieldingCatches,
      display: formatNumber(fieldingCatches),
      color: 'var(--color-forest)',
    },
    {
      label: 'Run-outs',
      value: fieldingRunOuts,
      display: formatNumber(fieldingRunOuts),
      color: 'var(--color-bronze)',
    },
    {
      label: 'Stumpings',
      value: fieldingStumpings,
      display: formatNumber(fieldingStumpings),
      color: 'var(--color-sage)',
    },
  ]

  const hasCareerHighlights =
    highestScore != null ||
    average != null ||
    strikeRate != null ||
    centuries != null ||
    fifties != null ||
    wickets != null ||
    bowlingAverage != null ||
    economy != null

  // Headline milestones shown as a compact highlight strip at the top of the
  // insights section: one batting, one bowling and one fielding figure.
  const careerHighlightItems = [
    ['Highest Score', formatHighestScore(highestScore), 'Best single innings'],
    ['Batting Average', formatDecimal(average), 'Runs per dismissal'],
    ['Centuries', formatNumber(centuries), '100+ run innings'],
    ['Wickets', formatNumber(wickets), 'Bowler-credited dismissals'],
    ['Catches', formatNumber(fieldingCatches), 'Fielding catches'],
    ['Economy Rate', formatDecimal(economy, 2), 'Runs per over'],
  ]

  const oppositionBars: InsightBar[] = topOpposition.map((item) => ({
    label: item.opposition,
    value: item.runs,
    display: formatNumber(item.runs),
  }))

  const hasAnyStatistics =
    overallRecord != null ||
    allCareer.status === 'error' ||
    allCareer.status === 'loading'

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <section
        aria-label={`${name} player profile`}
        className="surface-card flex flex-wrap items-center justify-between gap-4 rounded-panel p-4"
      >
        <div className="flex min-w-0 items-center gap-3">
          <div
            aria-hidden="true"
            className="flex size-14 shrink-0 flex-col items-center justify-center rounded-md bg-forest font-heading text-caption font-semibold leading-tight text-white"
          >
            <span>{initials}</span>
            <span className="mt-0.5 text-micro font-normal text-white/70">
              {sourceNames.length > 0 ? sourceNames.length : '—'}
            </span>
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-heading text-title font-semibold leading-tight tracking-tight text-ink">
                {name}
              </h2>
              <span className="whitespace-nowrap rounded bg-sand px-2 py-1 text-micro text-muted">
                {sourceNames.length > 0
                  ? `${sourceNames.length} source name${sourceNames.length === 1 ? '' : 's'
                  }`
                  : 'No source names'}
              </span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-olive-slate">
              <span>{country ?? '—'}</span>
              <span>{age != null ? `${age} yrs` : '—'}</span>
              <span>{playingRole ?? '—'}</span>
            </div>
            <dl
              aria-label="Player profile metadata"
              className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-micro"
            >
              {[
                ['Country', country],
                ['Age', age != null ? String(age) : null],
                ['Playing role', playingRole],
                ['Batting style', battingStyle],
                ['Bowling style', bowlingStyle],
              ].map(([label, value]) => (
                <div key={label} className="flex items-center gap-1.5">
                  <dt className="text-muted">{label}</dt>
                  <dd className="text-ink">{value ?? '—'}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-1 text-micro text-muted">
              {profileVerified
                ? `Profile metadata source: ${player?.profile_source}${profileSourceId ? ` (${profileSourceId})` : ''
                }${dateOfBirth ? ` · Born ${dateOfBirth}` : ''}`
                : 'Profile metadata unavailable for this player.'}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('Player Comparison')}
            className="control inline-flex h-9 items-center gap-2 px-3 text-caption font-medium text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <ArrowLeftRight aria-hidden="true" size={14} />
            Compare Player
          </button>
          <button
            type="button"
            onClick={() => onNavigate('Performance Prediction')}
            style={{ color: 'var(--text-inverse)' }}
            className="inline-flex h-9 items-center gap-2 rounded-control bg-forest px-3 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <Sparkles aria-hidden="true" size={14} />
            Predict Performance
          </button>
        </div>
      </section>

      <section
        aria-label="Career statistics"
        className="flex flex-col gap-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-body font-medium text-ink">Career statistics</h2>
          <p className="text-micro text-muted">
            {allCareer.status === 'loading'
              ? 'Loading career statistics...'
              : 'All formats combined · Super-overs excluded'}
          </p>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {careerCards.map(({ label, value, detail }) => (
            <article key={label} className="surface-card min-w-0 rounded-card p-3">
              <p className="text-micro text-muted">{label}</p>
              <p className="mt-1 font-heading text-title font-semibold leading-tight tabular-nums text-ink">
                {value}
              </p>
              <p className="mt-1 text-micro text-muted">{detail}</p>
            </article>
          ))}
        </div>
      </section>

      <section
        aria-labelledby="graph-section-title"
        className="flex flex-col gap-3"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="graph-section-title" className="text-body font-medium text-ink">
              Performance graphs
            </h2>
            <p className="mt-0.5 text-micro text-muted">
              Yearly {format} batting and bowling form · Change format to
              update both graphs. Career statistics above stay unchanged.
            </p>
          </div>
          <div
            role="group"
            aria-label="Graph format"
            className="inline-flex h-8 items-center rounded-control border border-border-default bg-white p-1"
          >
            {profileFormats.map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={format === item}
                onClick={() => setFormat(item)}
                style={{
                  color: format === item ? 'var(--text-inverse)' : undefined,
                }}
                className={`h-full rounded px-3 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${format === item ? 'bg-forest text-white' : 'text-ink hover:bg-sand'
                  }`}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <section
            aria-labelledby="batting-analytics-title"
            className="surface-card rounded-panel p-4"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3
                  id="batting-analytics-title"
                  className="text-caption font-medium text-ink"
                >
                  Batting analytics · {format}
                </h3>
                <p className="mt-1 text-micro text-muted">
                  {battingTrend.length === 0
                    ? `No yearly ${format} batting statistics available`
                    : `Last ${battingTrend.length} year${battingTrend.length === 1 ? '' : 's'} with ${format} batting statistics`}
                </p>
              </div>
              <div
                role="group"
                aria-label="Batting chart metric"
                className="inline-flex rounded-control border border-border-default bg-sand p-1"
              >
                {battingMetrics.map((item) => (
                  <button
                    key={item}
                    type="button"
                    aria-pressed={battingMetric === item}
                    onClick={() => setBattingMetric(item)}
                    style={{
                      color: battingMetric === item ? 'var(--text-inverse)' : undefined,
                    }}
                    className={`rounded px-2 py-1 text-micro ${battingMetric === item
                        ? 'bg-forest text-white'
                        : 'text-ink hover:bg-white/70'
                      }`}
                  >
                    {item}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-3 flex items-center justify-between border-t border-border-subtle pt-2 text-micro text-olive-slate">
              <span className="flex items-center gap-1.5">
                <span aria-hidden="true" className="h-px w-3 bg-sage" />
                {battingMetric === 'Average'
                  ? 'Batting Average (runs / dismissal)'
                  : battingMetric === 'Strike Rate'
                    ? 'Strike Rate (runs / 100 balls)'
                    : 'Runs scored'}
              </span>
              <span>
                {battingTrend.length === 0 ? 'No data' : 'Real yearly statistics'}
              </span>
            </div>
            <div className="mt-2 h-64">
              {graphLoading ? (
                <div className="flex h-full items-center justify-center rounded-card border border-border-subtle bg-subtle/50 p-4 text-center">
                  <p className="text-caption text-muted">
                    Loading {format} batting statistics...
                  </p>
                </div>
              ) : graphEmpty ? (
                <div className="flex h-full items-center justify-center rounded-card border border-border-subtle bg-subtle/50 p-4 text-center">
                  <p className="text-caption text-muted">
                    No yearly {format} batting statistics available for this player.
                  </p>
                </div>
              ) : (
                <PlayerTrendChart
                  variant="batting"
                  data={battingTrend}
                  metric={battingMetric}
                  label={`Real ${format} ${battingMetric.toLowerCase()} trend from yearly statistics`}
                />
              )}
            </div>
          </section>

          <section
            aria-labelledby="bowling-analytics-title"
            className="surface-card rounded-panel p-4"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3
                  id="bowling-analytics-title"
                  className="text-caption font-medium text-ink"
                >
                  Bowling analytics · {format}
                </h3>
                <p className="mt-1 text-micro text-muted">
                  {bowlingTrend.length === 0
                    ? `No yearly ${format} bowling statistics available`
                    : `Last ${bowlingTrend.length} year${bowlingTrend.length === 1 ? '' : 's'} with ${format} bowling statistics`}
                </p>
              </div>
              <div
                role="group"
                aria-label="Bowling chart metric"
                className="inline-flex rounded-control border border-border-default bg-sand p-1"
              >
                {bowlingMetrics.map((item) => (
                  <button
                    key={item}
                    type="button"
                    aria-pressed={bowlingMetric === item}
                    onClick={() => setBowlingMetric(item)}
                    style={{
                      color: bowlingMetric === item ? 'var(--text-inverse)' : undefined,
                    }}
                    className={`rounded px-2 py-1 text-micro ${bowlingMetric === item
                        ? 'bg-forest text-white'
                        : 'text-ink hover:bg-white/70'
                      }`}
                  >
                    {item}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-3 flex items-center justify-between border-t border-border-subtle pt-2 text-micro text-olive-slate">
              <span className="flex items-center gap-1.5">
                <span aria-hidden="true" className="h-px w-3 bg-sage" />
                {bowlingMetric === 'Wickets'
                  ? 'Wickets taken'
                  : bowlingMetric === 'Economy'
                    ? 'Economy Rate (runs per over)'
                    : 'Bowling Average (runs / wicket)'}
              </span>
              <span>
                {bowlingTrend.length === 0 ? 'No data' : 'Real yearly statistics'}
              </span>
            </div>
            <div className="mt-2 h-64">
              {graphLoading ? (
                <div className="flex h-full items-center justify-center rounded-card border border-border-subtle bg-subtle/50 p-4 text-center">
                  <p className="text-caption text-muted">
                    Loading {format} bowling statistics...
                  </p>
                </div>
              ) : bowlingTrend.length === 0 ? (
                <div className="flex h-full items-center justify-center rounded-card border border-border-subtle bg-subtle/50 p-4 text-center">
                  <p className="text-caption text-muted">
                    No yearly {format} bowling statistics available for this player.
                  </p>
                </div>
              ) : (
                <PlayerTrendChart
                  variant="bowling"
                  data={bowlingTrend}
                  metric={bowlingMetric}
                  label={`Real ${format} bowling ${bowlingMetric.toLowerCase()} trend from yearly statistics`}
                />
              )}
            </div>
          </section>
        </div>

        {graphError != null && (
          <div className="flex flex-wrap items-center gap-3 rounded-card border border-border-subtle bg-white/50 p-4">
            <p className="text-micro text-muted">
              {`Could not load ${format} graph data. ${describeGraphError(graphError)}`}
            </p>
            <button
              type="button"
              onClick={retry}
              className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-3 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            >
              Retry
            </button>
          </div>
        )}
      </section>

      {hasAnyStatistics && (
        <section
          aria-labelledby="profile-insights-title"
          className="flex flex-col gap-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="profile-insights-title"
              className="text-body font-medium text-ink"
            >
              Profile insights
            </h2>
            <p className="text-micro text-muted">
              Career statistics · All formats · Super-overs excluded
              {overallRecord == null ? ' · No career statistics available' : ''}
            </p>
          </div>

          {hasCareerHighlights && (
            <div
              role="list"
              aria-label="Career highlights"
              className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6"
            >
              {careerHighlightItems.map(([label, value, detail]) => (
                <article
                  key={label}
                  role="listitem"
                  className="surface-card min-w-0 rounded-card p-3"
                >
                  <p className="text-micro text-muted">{label}</p>
                  <p className="mt-1 font-heading text-title font-semibold leading-tight tabular-nums text-ink">
                    {value}
                  </p>
                  <p className="mt-1 text-micro text-muted">{detail}</p>
                </article>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            {hasBattingInsights && (
              <article
                aria-labelledby="batting-insights-title"
                className="surface-card flex min-w-0 flex-col rounded-card p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3
                    id="batting-insights-title"
                    className="text-caption font-semibold text-ink"
                  >
                    Batting milestones
                  </h3>
                  <span className="text-micro text-muted">Innings</span>
                </div>
                <div className="mt-3 min-h-44 flex-1">
                  <ColumnChart
                    data={battingMilestones}
                    label="Batting innings by milestone: hundreds, fifties and under 50"
                  />
                </div>
                <dl className="mt-auto grid grid-cols-3 gap-x-4 gap-y-2 border-t border-border-subtle pt-3">
                  {[
                    ['Runs', formatNumber(runs)],
                    ['Average', formatDecimal(average)],
                    ['Strike Rate', formatDecimal(strikeRate)],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-micro text-muted">{label}</dt>
                      <dd className="text-caption font-medium tabular-nums text-ink">
                        {value}
                      </dd>
                    </div>
                  ))}
                </dl>
              </article>
            )}

            {hasBowlingInsights && (
              <article
                aria-labelledby="bowling-insights-title"
                className="surface-card flex min-w-0 flex-col rounded-card p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3
                    id="bowling-insights-title"
                    className="text-caption font-semibold text-ink"
                  >
                    Bowling output
                  </h3>
                  <span className="text-micro text-muted">Counts</span>
                </div>
                <div className="mt-3 min-h-44 flex-1">
                  <LollipopChart
                    data={bowlingBars}
                    label="Career bowling innings, wickets and maidens lollipop chart"
                  />
                </div>
                <dl className="mt-auto grid grid-cols-3 gap-x-4 gap-y-2 border-t border-border-subtle pt-3">
                  {[
                    ['Average', formatDecimal(bowlingAverage, 2)],
                    ['Economy', formatDecimal(economy, 2)],
                    ['Strike Rate', formatDecimal(bowlingStrikeRate, 1)],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-micro text-muted">{label}</dt>
                      <dd className="text-caption font-medium tabular-nums text-ink">
                        {value}
                      </dd>
                    </div>
                  ))}
                </dl>
              </article>
            )}

            {hasFieldingInsights && (
              <article
                aria-labelledby="fielding-insights-title"
                className="surface-card flex min-w-0 flex-col rounded-card p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3
                    id="fielding-insights-title"
                    className="text-caption font-semibold text-ink"
                  >
                    Fielding dismissals
                  </h3>
                  <span className="text-micro text-muted">Composition</span>
                </div>
                <div className="mt-3 flex flex-1 flex-col items-center justify-center gap-3">
                  <div className="h-40 w-40 shrink-0">
                    <DonutChart
                      segments={fieldingSegments}
                      label="Fielding dismissals by type: catches, run-outs and stumpings"
                      centerValue={formatNumber(fieldingCatches != null || fieldingRunOuts != null || fieldingStumpings != null ? (fieldingCatches ?? 0) + (fieldingRunOuts ?? 0) + (fieldingStumpings ?? 0) : null)}
                      centerLabel="dismissals"
                    />
                  </div>
                  <div className="w-full min-w-0">
                    <DonutLegend segments={fieldingSegments} />
                  </div>
                </div>
                <p className="mt-auto border-t border-border-subtle pt-3 text-micro text-muted">
                  {fieldingInnings != null
                    ? `${formatNumber(fieldingInnings)} fielding innings recorded`
                    : 'Fielding innings not recorded'}
                </p>
              </article>
            )}
          </div>

          {topOpposition.length > 0 && (
            <article
              aria-labelledby="opposition-insights-title"
              className="surface-card rounded-card p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3
                    id="opposition-insights-title"
                    className="text-caption font-semibold text-ink"
                  >
                    Most runs by opposition
                  </h3>
                  <p className="mt-0.5 text-micro text-muted">
                    Top 5 run-scoring oppositions · All formats combined
                  </p>
                </div>
                <span className="text-micro text-muted">Runs · share of top 5</span>
              </div>
              <div className="mt-3 min-h-52">
                <HorizontalBarChart
                  data={oppositionBars}
                  unit="runs"
                  label="Runs scored against top oppositions chart"
                />
              </div>
            </article>
          )}
        </section>
      )}

      <section
        aria-labelledby="continue-analysis-title"
        className="rounded-panel bg-forest p-5 text-white"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h2 id="continue-analysis-title" className="text-caption font-medium">
              Continue analysis
            </h2>
            <p className="mt-2 inline-flex rounded border border-white/15 bg-white/5 px-2 py-1 text-micro text-white/75">
              ML Pipeline: Development — Model training pending
            </p>
            <p className="mt-2 max-w-xl text-caption leading-relaxed text-white/70">
              Historical records are separate from predictive outputs. Compare peers
              or preview planned ML projections.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigate('Player Comparison')}
              className="inline-flex h-9 items-center gap-2 rounded-control border border-white/15 bg-white/5 px-3 text-caption hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            >
              <ArrowLeftRight aria-hidden="true" size={14} />
              Open Player Comparison
            </button>
            <button
              type="button"
              onClick={() => onNavigate('Performance Prediction')}
              className="inline-flex h-9 items-center gap-2 rounded-control bg-bronze px-3 text-caption font-medium text-white hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            >
              <ChartNoAxesCombined aria-hidden="true" size={14} />
              Explore Performance Prediction
              <ArrowRight aria-hidden="true" size={14} />
            </button>
          </div>
        </div>
      </section>

      {Boolean(careerError || oppositionError) && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-card border border-border-subtle bg-white/50 p-4 text-center">
          <p className="text-micro text-muted">
            Some statistics could not be loaded. The profile remains available with
            the data that succeeded.
          </p>
          <button
            type="button"
            onClick={retry}
            className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-3 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Retry failed statistics
          </button>
        </div>
      )}
    </div>
  )
}

export default PlayerProfilePage
