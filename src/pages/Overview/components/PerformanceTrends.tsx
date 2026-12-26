import { useState } from 'react'
import type { OverviewResponse } from '../../../types/api'
import { formatCompactNumber, getFormatLabel, type MatchFormat } from '../overviewData'
import FormatTabs from './FormatTabs'

interface PerformanceTrendsProps {
  overview: OverviewResponse | null
}

function PerformanceTrends({ overview }: PerformanceTrendsProps) {
  const [format, setFormat] = useState<MatchFormat>('All')

  const distribution = overview?.format_distribution ?? []
  const totalMatches = distribution.reduce((sum, entry) => sum + entry.matches, 0)
  const visibleDistribution =
    format === 'All'
      ? distribution
      : distribution.filter((entry) => entry.format === format.toLowerCase())

  return (
    <section aria-labelledby="performance-trends-title" className="surface-card flex min-w-0 flex-col p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="performance-trends-title" className="text-body font-medium text-ink">Performance Trends</h2>
          <p className="mt-0.5 text-micro text-muted">
            Match format distribution · MongoDB-derived counts
          </p>
        </div>
        <FormatTabs value={format} onChange={setFormat} label="Performance trend format" />
      </div>

      <div className="mt-4 flex min-h-52 flex-1 flex-col justify-center gap-4">
        {visibleDistribution.length > 0 ? (
          visibleDistribution.map((entry) => {
            const share = totalMatches > 0 ? Math.max(2, (entry.matches / totalMatches) * 100) : 0
            return (
              <div key={entry.format}>
                <div className="mb-2 flex items-center justify-between gap-3 text-caption">
                  <span className="font-medium text-ink">{getFormatLabel(entry.format)}</span>
                  <span className="tabular-nums text-muted">{formatCompactNumber(entry.matches)} matches</span>
                </div>
                <div className="h-2 rounded-full bg-sand">
                  <div className="h-full rounded-full bg-sage" style={{ width: `${share}%` }} />
                </div>
              </div>
            )
          })
        ) : (
          <p className="text-center text-caption text-muted">
            No format distribution is available.
          </p>
        )}
      </div>
      <div className="mt-2 flex flex-wrap justify-between gap-2 border-t border-border-subtle pt-2 text-micro text-muted">
        <span>Match format distribution</span>
        <span>
          {format === 'All' ? 'All Formats' : format} · {formatCompactNumber(totalMatches)} total matches
        </span>
      </div>
    </section>
  )
}

export default PerformanceTrends
