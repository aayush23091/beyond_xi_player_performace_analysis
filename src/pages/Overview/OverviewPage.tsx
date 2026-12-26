import { useEffect, useState } from 'react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { getOverview } from '../../services/overview'
import type { OverviewResponse } from '../../types/api'
import KpiCards from './components/KpiCards'
import PerformanceTrends from './components/PerformanceTrends'
import PredictionBanner from './components/PredictionBanner'
import TopPerformers from './components/TopPerformers'
import WelcomeBanner from './components/WelcomeBanner'
import { getFormatLabel } from './overviewData'

interface OverviewPageProps {
  onNavigate: (page: string) => void
}

type LoadStatus = 'loading' | 'success' | 'error'

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 503) {
      return 'Overview data is temporarily unavailable. Please try again.'
    }
    if (error.status === 422) {
      return 'The overview request was rejected by the server.'
    }
    return `Could not load overview data (HTTP ${error.status}).`
  }
  if (error instanceof NetworkError) {
    return 'Network error. Check your connection and try again.'
  }
  if (error instanceof TimeoutError) {
    return 'The request timed out. Please try again.'
  }
  return error instanceof Error
    ? error.message || 'Could not load overview data. Please try again.'
    : 'Could not load overview data. Please try again.'
}

function OverviewLoading() {
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-4">
      <WelcomeBanner />
      <section aria-label="Dashboard summary" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[1, 2, 3, 4].map((item) => (
          <div key={item} className="surface-card min-h-[6.25rem] animate-pulse p-4">
            <div className="h-3 w-24 rounded bg-subtle" />
            <div className="mt-4 h-7 w-20 rounded bg-subtle" />
            <div className="mt-2 h-3 w-32 rounded bg-subtle" />
          </div>
        ))}
      </section>
      <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="surface-card min-h-80 animate-pulse p-4">
          <div className="h-4 w-36 rounded bg-subtle" />
          <div className="mt-6 h-2 w-full rounded bg-subtle" />
          <div className="mt-4 h-2 w-4/5 rounded bg-subtle" />
          <div className="mt-4 h-2 w-3/5 rounded bg-subtle" />
        </div>
        <div className="surface-card min-h-80 animate-pulse p-4">
          <div className="h-4 w-32 rounded bg-subtle" />
          <div className="mt-4 h-10 w-full rounded bg-subtle" />
          <div className="mt-3 h-10 w-full rounded bg-subtle" />
        </div>
      </div>
      <p className="sr-only">Loading overview data...</p>
    </div>
  )
}

function OverviewPage({ onNavigate }: OverviewPageProps) {
  const [retryToken, setRetryToken] = useState(0)
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    let cancelled = false

    getOverview()
      .then((response) => {
        if (cancelled) return
        setOverview(response)
        setError(null)
        setStatus('success')
      })
      .catch((nextError: unknown) => {
        if (cancelled) return
        setOverview(null)
        setError(nextError)
        setStatus('error')
      })

    return () => {
      cancelled = true
    }
  }, [retryToken])

  function retry() {
    setStatus('loading')
    setError(null)
    setOverview(null)
    setRetryToken((token) => token + 1)
  }

  if (status === 'loading') {
    return <OverviewLoading />
  }

  if (status === 'error' || !overview) {
    return (
      <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
        <WelcomeBanner />
        <section role="alert" className="surface-card flex flex-col items-center gap-3 p-8 text-center">
          <h2 className="text-caption font-semibold text-ink">Could not load overview</h2>
          <p className="max-w-xl text-caption text-muted">{getErrorMessage(error)}</p>
          <button
            type="button"
            onClick={retry}
            className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Retry
          </button>
        </section>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <WelcomeBanner />
      <KpiCards overview={overview} />
      <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[1.4fr_1fr]">
        <PerformanceTrends overview={overview} />
        <TopPerformers overview={overview} onNavigate={onNavigate} />
      </div>
      <section aria-label="Recent matches" className="surface-card p-4">
        <div>
          <h2 className="text-body font-medium text-ink">Recent Matches</h2>
          <p className="mt-0.5 text-micro text-muted">
            {overview.recent_matches.length > 0
              ? `${overview.recent_matches.length} recent match${overview.recent_matches.length === 1 ? '' : 'es'} loaded`
              : 'Recent match list is empty.'}
          </p>
        </div>
        {overview.recent_matches.length === 0 ? (
          <p className="mt-3 text-caption text-muted">No recent matches are available.</p>
        ) : (
          <ul className="mt-3 divide-y divide-border-subtle text-micro">
            {overview.recent_matches.slice(0, 5).map((match) => (
              <li key={match.match_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className="font-medium text-ink">
                  {match.team_names.join(' vs ') || match.match_id}
                </span>
                <span className="text-muted">
                  {match.dates?.[0] ?? 'Date unavailable'} · {getFormatLabel(match.format)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <PredictionBanner onNavigate={onNavigate} />
    </div>
  )
}

export default OverviewPage
