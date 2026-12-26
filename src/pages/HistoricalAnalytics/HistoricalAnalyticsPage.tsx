import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import {
  getDismissalAnalytics,
  getHistoricalTrends,
} from '../../services/historicalAnalytics'
import type {
  DismissalAnalyticsResponse,
  HistoricalTrendsResponse,
} from '../../types/api'
import {
  CoverageCard,
  DismissalCard,
  SummaryStat,
  TrendCard,
  YearlyTotalsCard,
} from './components/HistoricalVisualizations'
import {
  formatHistoricalLabel,
  historicalFormats,
  type HistoricalFormat,
} from './historicalTypes'

interface HistoricalAnalyticsPageProps {
  onNavigate: (page: string) => void
}

type LoadStatus = 'loading' | 'success' | 'error'

interface ResourceState<T> {
  key: string
  status: LoadStatus
  data: T | null
  error: unknown
}

const COVERAGE_START_YEAR = 2001
const COVERAGE_END_YEAR = 2026

function formatErrorMessage(error: unknown, subject: string): string {
  if (error instanceof ApiError) {
    if (error.status === 503) {
      return `${subject} is temporarily unavailable. Please try again.`
    }
    if (error.status === 422) {
      return `The ${subject.toLowerCase()} request was rejected. Check the selected filters.`
    }
    if (error.status === 404) {
      return `The ${subject.toLowerCase()} could not be found.`
    }
    return `Could not load ${subject.toLowerCase()} (HTTP ${error.status}).`
  }
  if (error instanceof NetworkError) {
    return 'Network error. Check your connection and try again.'
  }
  if (error instanceof TimeoutError) {
    return 'The request timed out. Please try again.'
  }
  return error instanceof Error && error.message
    ? error.message
    : `Could not load ${subject.toLowerCase()}. Please try again.`
}

function parseOptionalYear(value: string): number | null {
  const trimmed = value.trim()
  if (trimmed === '') return null
  const parsed = Number(trimmed)
  return Number.isInteger(parsed) ? parsed : null
}

function HistoricalAnalyticsPage({ onNavigate }: HistoricalAnalyticsPageProps) {
  const [format, setFormat] = useState<HistoricalFormat>('all')
  const [startYear, setStartYear] = useState('')
  const [endYear, setEndYear] = useState('')
  const [trendsRetryToken, setTrendsRetryToken] = useState(0)
  const [dismissalsRetryToken, setDismissalsRetryToken] = useState(0)

  const [trends, setTrends] = useState<ResourceState<HistoricalTrendsResponse>>({
    key: '',
    status: 'loading',
    data: null,
    error: null,
  })
  const [dismissals, setDismissals] = useState<
    ResourceState<DismissalAnalyticsResponse>
  >({ key: '', status: 'loading', data: null, error: null })

  const trendsSequence = useRef(0)
  const dismissalsSequence = useRef(0)

  const parsedStartYear = parseOptionalYear(startYear)
  const parsedEndYear = parseOptionalYear(endYear)
  const hasYearRange = parsedStartYear != null || parsedEndYear != null
  const reversedRange =
    parsedStartYear != null &&
    parsedEndYear != null &&
    parsedStartYear > parsedEndYear

  // While a year edit is invalid, no new year-filtered request is sent; the
  // last successful results stay visible alongside the validation message.
  const yearRequestError = reversedRange
    ? 'Start year must be on or before end year.'
    : ''
  const trendsKey = `${format}:${parsedStartYear ?? ''}:${parsedEndYear ?? ''}:${trendsRetryToken}`
  const dismissalsKey = `${format}:${parsedStartYear ?? ''}:${parsedEndYear ?? ''}:${dismissalsRetryToken}`

  useEffect(() => {
    if (reversedRange) return
    const sequence = ++trendsSequence.current
    let cancelled = false

    getHistoricalTrends({
      format,
      start_year: parsedStartYear ?? undefined,
      end_year: parsedEndYear ?? undefined,
    })
      .then((response) => {
        if (cancelled || sequence !== trendsSequence.current) return
        setTrends({ key: trendsKey, status: 'success', data: response, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled || sequence !== trendsSequence.current) return
        setTrends({ key: trendsKey, status: 'error', data: null, error })
      })

    return () => {
      cancelled = true
    }
  }, [trendsKey]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (reversedRange) return
    const sequence = ++dismissalsSequence.current
    let cancelled = false

    getDismissalAnalytics({
      format,
      start_year: parsedStartYear ?? undefined,
      end_year: parsedEndYear ?? undefined,
    })
      .then((response) => {
        if (cancelled || sequence !== dismissalsSequence.current) return
        setDismissals({ key: dismissalsKey, status: 'success', data: response, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled || sequence !== dismissalsSequence.current) return
        setDismissals({ key: dismissalsKey, status: 'error', data: null, error })
      })

    return () => {
      cancelled = true
    }
  }, [dismissalsKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const formatLabel = formatHistoricalLabel(format)

  const trendsLoading =
    !reversedRange && (trends.key !== trendsKey || trends.status === 'loading')
  const dismissalsLoading =
    !reversedRange &&
    (dismissals.key !== dismissalsKey || dismissals.status === 'loading')
  const trendsData = trends.key === trendsKey ? trends.data : null
  const dismissalsData =
    dismissals.key === dismissalsKey ? dismissals.data : null

  const trendsPoints = useMemo(
    () =>
      [...(trendsData?.points ?? [])].sort((left, right) => left.year - right.year),
    [trendsData],
  )
  const partialYears = useMemo(
    () => trendsData?.coverage.partial_years ?? [],
    [trendsData],
  )

  const latestPoint = trendsPoints.length
    ? trendsPoints[trendsPoints.length - 1]
    : null
  const latestWicketPoint = [...trendsPoints]
    .reverse()
    .find((point) => point.bowling_average != null)

  const coverage = trendsData?.coverage ?? null
  const latestBattingPoint = [...trendsPoints]
    .reverse()
    .find((point) => point.batting_average != null)

  const summaryCards = [
    {
      label: `Latest year (${latestPoint?.year ?? '—'})`,
      value: latestPoint
        ? `${latestPoint.matches.toLocaleString('en-US')} matches`
        : '—',
      description: latestPoint
        ? `${latestPoint.runs != null ? latestPoint.runs.toLocaleString('en-US') : '—'} runs · ${
            latestPoint.wickets != null
              ? latestPoint.wickets.toLocaleString('en-US')
              : '—'
          } wickets`
        : 'No yearly point available for this selection',
    },
    {
      label: 'Total dismissals',
      value: dismissalsData
        ? dismissalsData.total_dismissals.toLocaleString('en-US')
        : '—',
      description: dismissalsData
        ? `${formatLabel}${hasYearRange ? ' · selected year range' : ''}`
        : 'From the dismissal distribution endpoint',
    },
    {
      label: 'Latest batting average',
      value:
        latestBattingPoint?.batting_average != null
          ? latestBattingPoint.batting_average.toFixed(1)
          : '—',
      description: latestBattingPoint
        ? `Runs per dismissal · ${latestBattingPoint.year}${
            latestBattingPoint.partial ? ' (partial)' : ''
          }`
        : 'Not defined for the selected point',
    },
    {
      label: 'Latest bowling average',
      value:
        latestWicketPoint?.bowling_average != null
          ? latestWicketPoint.bowling_average.toFixed(1)
          : '—',
      description: latestWicketPoint
        ? `Runs conceded per wicket · ${latestWicketPoint.year}${
            latestWicketPoint.partial ? ' (partial)' : ''
          }`
        : 'Not defined for the selected point',
    },
  ]

  function changeFormat(next: HistoricalFormat) {
    if (next === format) return
    setFormat(next)
  }

  function updateStartYear(value: string) {
    setStartYear(value)
  }

  function updateEndYear(value: string) {
    setEndYear(value)
  }

  function resetYears() {
    setStartYear('')
    setEndYear('')
  }

  function retryTrends() {
    setTrendsRetryToken((token) => token + 1)
  }

  function retryDismissals() {
    setDismissalsRetryToken((token) => token + 1)
  }

  const trendsErrorMessage =
    trends.key === trendsKey && trends.status === 'error'
      ? formatErrorMessage(trends.error, 'Historical trends')
      : ''
  const dismissalsErrorMessage =
    dismissals.key === dismissalsKey && dismissals.status === 'error'
      ? formatErrorMessage(dismissals.error, 'Dismissal distribution')
      : ''

  const yearlyPoints = useMemo(
    () =>
      trendsPoints.map((point) => ({
        ...point,
        partial: point.partial || partialYears.includes(point.year),
      })),
    [trendsPoints, partialYears],
  )

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-52">
          <h1 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
            Historical analytics.
          </h1>
          <p className="mt-1 max-w-2xl text-caption leading-relaxed text-muted">
            Yearly scoring trends and dismissal distribution from the verified
            historical dataset. Coverage runs from {COVERAGE_START_YEAR} to{' '}
            {COVERAGE_END_YEAR}; {COVERAGE_END_YEAR} is a partial year.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-start gap-3 sm:justify-end">
          <div
            role="group"
            aria-label="Filter by cricket format"
            className="flex items-center rounded-control border border-border-default bg-white p-0.5"
          >
            {historicalFormats.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={format === item.value}
                onClick={() => changeFormat(item.value)}
                style={{
                  color:
                    format === item.value
                      ? 'var(--text-inverse)'
                      : 'var(--text-tertiary)',
                }}
                className={`whitespace-nowrap rounded px-2 py-1.5 text-[9px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  format === item.value
                    ? 'bg-forest text-white'
                    : 'text-muted hover:bg-sand'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section
        aria-label="Year filters"
        className="surface-card flex flex-wrap items-end gap-4 rounded-panel p-4"
      >
        <div>
          <label
            htmlFor="historical-start-year"
            className="mb-1 block text-micro text-muted"
          >
            Start year
          </label>
          <input
            id="historical-start-year"
            type="number"
            inputMode="numeric"
            min={COVERAGE_START_YEAR}
            max={COVERAGE_END_YEAR}
            placeholder={String(COVERAGE_START_YEAR)}
            value={startYear}
            onChange={(event) => updateStartYear(event.target.value)}
            className="control h-8 w-28 px-2 text-caption text-ink"
          />
        </div>
        <div>
          <label
            htmlFor="historical-end-year"
            className="mb-1 block text-micro text-muted"
          >
            End year
          </label>
          <input
            id="historical-end-year"
            type="number"
            inputMode="numeric"
            min={COVERAGE_START_YEAR}
            max={COVERAGE_END_YEAR}
            placeholder={String(COVERAGE_END_YEAR)}
            value={endYear}
            onChange={(event) => updateEndYear(event.target.value)}
            className="control h-8 w-28 px-2 text-caption text-ink"
          />
        </div>
        <button
          type="button"
          onClick={resetYears}
          disabled={!hasYearRange}
          className="control h-8 px-3 text-caption text-muted hover:bg-subtle disabled:opacity-50"
        >
          Reset years
        </button>
        <p className="max-w-xl text-[10px] leading-relaxed text-muted">
          Year filters apply to both the historical trends and dismissal endpoints.
        </p>
        {reversedRange && (
          <p
            role="alert"
            className="w-full text-caption text-[color:var(--color-bronze)]"
          >
            {yearRequestError} The previous year-range results are kept until the range
            is valid.
          </p>
        )}
      </section>

      <section
        aria-label="Historical summary"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {summaryCards.map((card) => (
          <SummaryStat
            key={card.label}
            label={card.label}
            value={card.value}
            description={card.description}
          />
        ))}
      </section>

      <CoverageCard coverage={coverage} />

      <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2">
        <TrendCard
          points={yearlyPoints}
          partialYears={partialYears}
          loading={trendsLoading}
          errorMessage={reversedRange ? yearRequestError : trendsErrorMessage}
          onRetry={retryTrends}
        />
        <YearlyTotalsCard
          points={yearlyPoints}
          loading={trendsLoading}
          errorMessage={reversedRange ? yearRequestError : trendsErrorMessage}
          onRetry={retryTrends}
        />
        <DismissalCard
          items={dismissalsData?.items ?? []}
          totalDismissals={dismissalsData?.total_dismissals ?? 0}
          loading={dismissalsLoading}
          errorMessage={reversedRange ? yearRequestError : dismissalsErrorMessage}
          onRetry={retryDismissals}
        />
      </div>

      <section className="flex flex-wrap items-center justify-between gap-3 rounded-panel bg-forest px-5 py-4 text-white">
        <div className="min-w-0">
          <h2 className="font-heading text-body font-medium">
            Explore individual players
          </h2>
          <p className="mt-1 max-w-2xl text-caption text-white/70">
            Browse the player directory for rankings, profiles and comparisons.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('Player Explorer')}
          className="inline-flex h-9 items-center gap-2 rounded-control border border-white/20 px-3 text-caption text-white transition-colors hover:bg-white/10"
        >
          Open Player Explorer
        </button>
      </section>

      <p className="px-1 text-[10px] leading-relaxed text-muted">
        All values on this page come from the verified FastAPI endpoints{' '}
        <code>/api/v1/analytics/historical</code> and{' '}
        <code>/api/v1/analytics/historical/dismissals</code>. Ratios are computed by
        the backend from summed numerators and denominators and never averaged in the
        frontend. Missing values are shown as “—” and are never treated as zero.{' '}
        {COVERAGE_END_YEAR} is a partial year — the dataset is complete only through
        its as-of date.
      </p>
    </div>
  )
}

export default HistoricalAnalyticsPage
