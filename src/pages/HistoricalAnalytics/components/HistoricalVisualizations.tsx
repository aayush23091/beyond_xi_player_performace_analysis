import { useId, useState, type ReactNode } from 'react'
import type {
  DismissalItem,
  HistoricalCoverage,
  HistoricalTrendPoint,
} from '../../../types/api'
import {
  displayDismissalKind,
  formatDecimal,
  formatInteger,
  formatSharePercent,
} from '../historicalUtils'

/* ------------------------------------------------------------------ */
/* Shared helpers                                                      */
/* ------------------------------------------------------------------ */

const DISMISSAL_COLORS = [
  'var(--color-forest)',
  'var(--color-sage)',
  'var(--color-bronze)',
  'var(--color-olive-slate)',
  'var(--color-stone)',
]

function buildDismissalGradient(items: DismissalItem[]): string {
  const stops: string[] = []
  let offset = 0
  for (const item of items) {
    if (item.count <= 0 || item.share == null) continue
    const start = offset
    offset += item.share
    stops.push(
      `${DISMISSAL_COLORS[stops.length % DISMISSAL_COLORS.length]} ${start * 100}% ${offset * 100}%`,
    )
  }
  return stops.length ? `conic-gradient(${stops.join(', ')})` : 'var(--color-stone)'
}

interface AnalyticsCardProps {
  title: string
  subtitle: string
  badge: string
  children: ReactNode
  className?: string
}

function AnalyticsCard({
  title,
  subtitle,
  badge,
  children,
  className = '',
}: AnalyticsCardProps) {
  return (
    <section className={`surface-card min-w-0 rounded-panel p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="font-heading text-body font-semibold leading-tight text-ink">
            {title}
          </h2>
          <p className="mt-1 text-micro leading-relaxed text-muted">{subtitle}</p>
        </div>
        <span className="shrink-0 rounded-full bg-sand px-2 py-1 text-[9px] text-muted">
          {badge}
        </span>
      </div>
      {children}
    </section>
  )
}

interface EmptyChartProps {
  label: string
  actionLabel?: string
  onAction?: () => void
}

function EmptyChart({ label, actionLabel, onAction }: EmptyChartProps) {
  return (
    <div className="flex min-h-40 flex-col items-center justify-center gap-3 rounded-control border border-dashed border-border-default px-5 text-center text-caption text-muted">
      <p>{label}</p>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="control inline-flex h-8 items-center rounded-control bg-forest px-3 text-micro font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          {actionLabel}
        </button>
      )}
    </div>
  )
}

function ErrorChart({
  title,
  message,
  onRetry,
}: {
  title: string
  message: string
  onRetry: () => void
}) {
  return (
    <div
      role="alert"
      className="flex min-h-40 flex-col items-center justify-center gap-3 rounded-control border border-border-default px-5 text-center"
    >
      <p className="text-caption font-semibold text-ink">{title}</p>
      <p className="max-w-md text-caption text-muted">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="control inline-flex h-8 items-center rounded-control bg-forest px-3 text-micro font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
      >
        Retry
      </button>
    </div>
  )
}

function LoadingChart({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-40 flex-col items-center justify-center gap-2 rounded-control border border-dashed border-border-default px-5 text-center"
    >
      <div className="h-2 w-36 animate-pulse rounded bg-subtle" />
      <div className="h-2 w-24 animate-pulse rounded bg-subtle" />
      <p className="text-micro text-muted">{label}</p>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Scoring evolution across years                                      */
/* ------------------------------------------------------------------ */

type TrendMetricKey =
  | 'runs'
  | 'batting_average'
  | 'batting_strike_rate'
  | 'wickets'
  | 'bowling_average'
  | 'bowling_economy_rate'
  | 'bowling_strike_rate'

type TrendDisciplineKey = 'batting' | 'bowling'

interface TrendMetricDefinition {
  key: TrendMetricKey
  discipline: TrendDisciplineKey
  label: string
  name: string
  description: string
  color: string
  digits: number
}

const trendMetrics: TrendMetricDefinition[] = [
  {
    key: 'runs',
    discipline: 'batting',
    label: 'Runs',
    name: 'Batting runs',
    description: 'Total batting runs scored',
    color: 'var(--color-forest)',
    digits: 0,
  },
  {
    key: 'batting_average',
    discipline: 'batting',
    label: 'Batting Avg',
    name: 'Batting average',
    description: 'Runs per dismissal',
    color: 'var(--color-bronze)',
    digits: 1,
  },
  {
    key: 'batting_strike_rate',
    discipline: 'batting',
    label: 'Batting SR',
    name: 'Batting strike rate',
    description: 'Runs per 100 balls',
    color: 'var(--color-sage)',
    digits: 1,
  },
  {
    key: 'wickets',
    discipline: 'bowling',
    label: 'Wickets',
    name: 'Wickets',
    description: 'Bowling wickets credited',
    color: 'var(--color-olive-slate)',
    digits: 0,
  },
  {
    key: 'bowling_average',
    discipline: 'bowling',
    label: 'Bowling Avg',
    name: 'Bowling average',
    description: 'Runs conceded per wicket',
    color: 'var(--color-bronze)',
    digits: 1,
  },
  {
    key: 'bowling_economy_rate',
    discipline: 'bowling',
    label: 'Bowling Econ',
    name: 'Bowling economy rate',
    description: 'Runs conceded per over',
    color: 'var(--color-sage)',
    digits: 2,
  },
  {
    key: 'bowling_strike_rate',
    discipline: 'bowling',
    label: 'Bowling SR',
    name: 'Bowling strike rate',
    description: 'Balls per wicket',
    color: 'var(--color-forest)',
    digits: 1,
  },
]

const trendDisciplines: Array<{ key: TrendDisciplineKey; label: string }> = [
  { key: 'batting', label: 'Batting' },
  { key: 'bowling', label: 'Bowling' },
]

function trendValue(point: HistoricalTrendPoint, key: TrendMetricKey): number | null {
  return point[key]
}

interface TrendEntry {
  index: number
  year: number
  value: number | null
  partial: boolean
}

interface TrendSegment {
  year: number
  x: number
  y: number
  value: number
  partial: boolean
}

function niceBounds(values: number[]): { min: number; max: number } {
  if (values.length === 0) return { min: 0, max: 1 }
  const rawMin = Math.min(...values)
  const rawMax = Math.max(...values)
  if (rawMin === rawMax) {
    const padding = Math.abs(rawMin) * 0.1 || 1
    return { min: rawMin - padding, max: rawMax + padding }
  }
  const padding = (rawMax - rawMin) * 0.1
  const min = rawMin >= 0 ? Math.max(0, rawMin - padding) : rawMin - padding
  const max = rawMax + padding
  return { min, max }
}

const trendWidth = 720
const trendHeight = 268
const trendLeft = 54
const trendRight = 670
const trendTop = 22
const trendBottom = 196

export function TrendCard({
  points,
  partialYears,
  loading = false,
  onRetry,
  errorMessage,
}: {
  points: HistoricalTrendPoint[]
  partialYears: number[]
  loading?: boolean
  errorMessage?: string
  onRetry: () => void
}) {
  const [discipline, setDiscipline] = useState<TrendDisciplineKey>('batting')
  const [metricKey, setMetricKey] = useState<TrendMetricKey>('batting_strike_rate')
  const chartId = useId()

  if (loading) {
    return (
      <AnalyticsCard
        title="Scoring evolution across years"
        subtitle="Yearly aggregates from the historical trends endpoint"
        badge="API"
        className="col-span-full"
      >
        <LoadingChart label="Loading historical trends..." />
      </AnalyticsCard>
    )
  }

  if (errorMessage) {
    return (
      <AnalyticsCard
        title="Scoring evolution across years"
        subtitle="Yearly aggregates from the historical trends endpoint"
        badge="API"
        className="col-span-full"
      >
        <ErrorChart
          title="Could not load historical trends"
          message={errorMessage}
          onRetry={onRetry}
        />
      </AnalyticsCard>
    )
  }

  if (points.length === 0) {
    return (
      <AnalyticsCard
        title="Scoring evolution across years"
        subtitle="Yearly aggregates from the historical trends endpoint"
        badge="API"
        className="col-span-full"
      >
        <EmptyChart label="No historical points are available for this format and year range." />
      </AnalyticsCard>
    )
  }

  const disciplineMetrics = trendMetrics.filter(
    (metric) => metric.discipline === discipline,
  )
  const metric =
    trendMetrics.find((item) => item.key === metricKey && item.discipline === discipline) ??
    disciplineMetrics[0]

  const entries: TrendEntry[] = points.map((point, index) => ({
    index,
    year: point.year,
    value: trendValue(point, metric.key),
    partial: point.partial || partialYears.includes(point.year),
  }))
  const definedEntries = entries.filter(
    (entry): entry is TrendEntry & { value: number } => entry.value != null,
  )

  const xForIndex = (index: number) => {
    if (points.length === 1) return (trendLeft + trendRight) / 2
    return trendLeft + (index / (points.length - 1)) * (trendRight - trendLeft)
  }

  const bounds = niceBounds(definedEntries.map((entry) => entry.value))
  const range = bounds.max - bounds.min || 1
  const yFor = (value: number) =>
    trendBottom - ((value - bounds.min) / range) * (trendBottom - trendTop)

  const segments: TrendSegment[] = definedEntries.map((entry) => ({
    year: entry.year,
    x: xForIndex(entry.index),
    y: yFor(entry.value),
    value: entry.value,
    partial: entry.partial,
  }))
  const path = segments
    .map((segment, index) => {
      const previous = index > 0 ? segments[index - 1] : undefined
      const continues = previous != null && segment.year - previous.year === 1
      return `${index === 0 || !continues ? 'M' : 'L'} ${segment.x} ${segment.y}`
    })
    .join(' ')

  const yTicks = Array.from({ length: 5 }, (_, index) =>
    bounds.min + ((bounds.max - bounds.min) * index) / 4,
  )

  function selectDiscipline(next: TrendDisciplineKey) {
    if (next === discipline) return
    setDiscipline(next)
    const firstMetric = trendMetrics.find((item) => item.discipline === next)
    if (firstMetric) setMetricKey(firstMetric.key)
  }

  return (
    <AnalyticsCard
      title="Scoring evolution across years"
      subtitle="Yearly aggregates from the historical trends endpoint · ratios are not averaged across years"
      badge="API"
      className="col-span-full"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div
          role="group"
          aria-label="Metric discipline"
          className="flex items-center rounded-control border border-border-default bg-white p-0.5"
        >
          {trendDisciplines.map((item) => (
            <button
              key={item.key}
              type="button"
              aria-pressed={discipline === item.key}
              onClick={() => selectDiscipline(item.key)}
              style={{
                color: discipline === item.key ? 'var(--text-inverse)' : 'var(--text-tertiary)',
              }}
              className={`rounded px-2 py-1 text-[9px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                discipline === item.key ? 'bg-forest' : 'hover:bg-sand'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div
          role="group"
          aria-label="Trend metric"
          className="flex flex-wrap items-center justify-end gap-x-4 gap-y-2"
        >
          {disciplineMetrics.map((item) => (
            <button
              key={item.key}
              type="button"
              aria-pressed={metric.key === item.key}
              onClick={() => setMetricKey(item.key)}
              title={`${item.name} — ${item.description}`}
              style={{
                color:
                  metric.key === item.key
                    ? 'var(--text-primary)'
                    : 'var(--text-tertiary)',
              }}
              className={`inline-flex items-center gap-1.5 rounded px-1.5 py-1 text-micro focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                metric.key === item.key ? 'font-medium' : 'hover:bg-sand'
              }`}
            >
              <span
                className="size-2 rounded-full"
                style={{
                  backgroundColor: item.color,
                  opacity: metric.key === item.key ? 1 : 0.3,
                }}
              />
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {segments.length === 0 ? (
        <EmptyChart
          label={`No ${metric.name.toLowerCase()} values are available for this selection.`}
        />
      ) : (
        <>
          <div className="mb-2 flex flex-wrap justify-between gap-2 px-1 text-[9px] text-muted">
            <span>
              {metric.name} ({metric.description.toLowerCase()}) · one metric at a time so
              runs, wickets, averages and rates never share a misleading scale
            </span>
            <span>
              {definedEntries.length} of {points.length} years with a value
            </span>
          </div>
          <svg
            role="img"
            aria-label={`Yearly historical trend for ${metric.name}`}
            viewBox={`0 0 ${trendWidth} ${trendHeight}`}
            className="h-auto max-h-72 w-full"
          >
            <defs>
              <clipPath id={chartId}>
                <rect
                  x={trendLeft}
                  y={trendTop}
                  width={trendRight - trendLeft}
                  height={trendBottom - trendTop}
                />
              </clipPath>
            </defs>
            {yTicks.map((tick, index) => {
              const y = trendBottom - (index / Math.max(yTicks.length - 1, 1)) * (trendBottom - trendTop)
              return (
                <g key={`tick-${index}`}>
                  <line
                    x1={trendLeft}
                    x2={trendRight}
                    y1={y}
                    y2={y}
                    stroke="var(--border-subtle)"
                    strokeDasharray="2 4"
                    vectorEffect="non-scaling-stroke"
                  />
                  <text
                    x={trendLeft - 10}
                    y={y + 3}
                    textAnchor="end"
                    fill="var(--text-tertiary)"
                    fontSize="9"
                  >
                    {formatDecimal(tick, metric.digits)}
                  </text>
                </g>
              )
            })}
            <g clipPath={`url(#${chartId})`}>
              <g>
                <path
                  d={path}
                  fill="none"
                  stroke={metric.color}
                  strokeWidth="2"
                  vectorEffect="non-scaling-stroke"
                />
                {segments.map((segment) => (
                  <circle
                    key={`${metric.key}-${segment.year}`}
                    cx={segment.x}
                    cy={segment.y}
                    r="3"
                    fill={metric.color}
                  >
                    <title>
                      {`${segment.year}${segment.partial ? ' (partial)' : ''} · ${metric.name}: ${formatDecimal(segment.value, metric.digits)}`}
                    </title>
                  </circle>
                ))}
              </g>
            </g>
            {(() => {
              // Thin the year labels so they never overlap on a long series.
              // A label is drawn only when it sits at least one step beyond
              // the previous drawn label, measured on the 720-wide viewBox.
              const plotWidth = trendRight - trendLeft
              const step =
                points.length > 1 ? plotWidth / (points.length - 1) : plotWidth
              const minGap = 34
              const every = Math.max(1, Math.ceil(minGap / Math.max(step, 1)))
              const lastIndex = points.length - 1
              const visibleIndexes = new Set<number>()
              for (let index = 0; index <= lastIndex; index += every) {
                visibleIndexes.add(index)
              }
              // Keep the latest year visible when it would otherwise be
              // dropped, replacing a neighbouring label if it would collide.
              if (lastIndex >= 0) {
                const previousOfLast = lastIndex - every
                if (previousOfLast >= 0) {
                  visibleIndexes.delete(previousOfLast)
                }
                if (lastIndex - 1 >= 0 && every > 1) {
                  visibleIndexes.delete(lastIndex - 1)
                }
                visibleIndexes.add(lastIndex)
              }
              return points.map((point, index) => {
                if (!visibleIndexes.has(index)) return null
                const isPartial = point.partial || partialYears.includes(point.year)
                return (
                  <text
                    key={point.year}
                    x={xForIndex(index)}
                    y={trendBottom + 30}
                    textAnchor="middle"
                    fill="var(--text-tertiary)"
                    fontSize="9"
                  >
                    {isPartial ? `${point.year}*` : point.year}
                  </text>
                )
              })
            })()}
          </svg>
          {points.length > definedEntries.length && (
            <p className="mt-1 text-[10px] text-muted">
              {points.length - definedEntries.length}{' '}
              {points.length - definedEntries.length === 1 ? 'year has' : 'years have'} no{' '}
              {metric.name.toLowerCase()} value and {points.length - definedEntries.length === 1 ? 'is' : 'are'}{' '}
              left as a gap, never plotted as zero.
            </p>
          )}
          {points.some((point) => point.partial || partialYears.includes(point.year)) && (
            <p className="mt-1 text-[10px] text-muted">
              * Partial year — the dataset is only complete through its as-of date, so this
              year is not a full calendar year.
            </p>
          )}
        </>
      )}
    </AnalyticsCard>
  )
}

/* ------------------------------------------------------------------ */
/* Yearly totals (matches, runs, wickets)                              */
/* ------------------------------------------------------------------ */

export function YearlyTotalsCard({
  points,
  loading = false,
  errorMessage,
  onRetry,
}: {
  points: HistoricalTrendPoint[]
  loading?: boolean
  errorMessage?: string
  onRetry: () => void
}) {
  const maxRuns = Math.max(...points.map((point) => point.runs ?? 0), 1)
  return (
    <AnalyticsCard
      title="Yearly volume"
      subtitle="Distinct matches, batting runs and bowling wickets by year"
      badge="API"
    >
      {loading ? (
        <LoadingChart label="Loading yearly volume..." />
      ) : errorMessage ? (
        <ErrorChart
          title="Could not load yearly volume"
          message={errorMessage}
          onRetry={onRetry}
        />
      ) : points.length === 0 ? (
        <EmptyChart label="No yearly totals are available for this selection." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] border-collapse text-left">
            <thead>
              <tr className="border-b border-border-subtle text-[9px] font-medium text-muted">
                <th scope="col" className="py-2 pr-4">Year</th>
                <th scope="col" className="px-3 py-2 text-right">Matches</th>
                <th scope="col" className="px-3 py-2 text-right">Runs</th>
                <th scope="col" className="px-3 py-2 text-right">Wickets</th>
                <th scope="col" className="pl-3 py-2">Run volume</th>
              </tr>
            </thead>
            <tbody>
              {points.map((point) => {
                const isPartial = point.partial
                return (
                  <tr
                    key={point.year}
                    className="border-b border-border-subtle text-caption last:border-0"
                  >
                    <th scope="row" className="whitespace-nowrap py-2 pr-4 font-medium text-ink">
                      {isPartial ? `${point.year} (partial)` : point.year}
                    </th>
                    <td className="px-3 py-2 text-right tabular-nums text-ink">
                      {formatInteger(point.matches)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-ink">
                      {formatInteger(point.runs)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-ink">
                      {formatInteger(point.wickets)}
                    </td>
                    <td className="pl-3 py-2">
                      <span className="block h-1.5 min-w-24 rounded-full bg-sand">
                        {point.runs != null && (
                          <span
                            className="block h-full rounded-full bg-sage"
                            style={{ width: `${Math.max((point.runs / maxRuns) * 100, 2)}%` }}
                          />
                        )}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </AnalyticsCard>
  )
}

/* ------------------------------------------------------------------ */
/* Dismissal distribution                                              */
/* ------------------------------------------------------------------ */

export function DismissalCard({
  items,
  totalDismissals,
  loading = false,
  errorMessage,
  onRetry,
}: {
  items: DismissalItem[]
  totalDismissals: number
  loading?: boolean
  errorMessage?: string
  onRetry: () => void
}) {
  if (loading) {
    return (
      <AnalyticsCard
        title="Dismissal distribution"
        subtitle="Share of regulation international wickets by dismissal kind"
        badge="API"
      >
        <LoadingChart label="Loading dismissal distribution..." />
      </AnalyticsCard>
    )
  }

  if (errorMessage) {
    return (
      <AnalyticsCard
        title="Dismissal distribution"
        subtitle="Share of regulation international wickets by dismissal kind"
        badge="API"
      >
        <ErrorChart
          title="Could not load dismissal distribution"
          message={errorMessage}
          onRetry={onRetry}
        />
      </AnalyticsCard>
    )
  }

  if (totalDismissals === 0) {
    return (
      <AnalyticsCard
        title="Dismissal distribution"
        subtitle="Share of regulation international wickets by dismissal kind"
        badge="API"
      >
        <EmptyChart label="No dismissals are available for this selection." />
      </AnalyticsCard>
    )
  }

  // Shares are taken from the backend verbatim (count / total_dismissals). The
  // conic gradient uses the same values so the donut matches the legend.
  const colorByKind = new Map(
    items.map((item, index) => [
      item.kind,
      DISMISSAL_COLORS[index % DISMISSAL_COLORS.length],
    ]),
  )
  const gradient = buildDismissalGradient(items)

  return (
    <AnalyticsCard
      title="Dismissal distribution"
      subtitle="All 14 source dismissal kinds, preserved verbatim · share = count / total dismissals"
      badge="API"
    >
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center">
        <div
          role="img"
          aria-label={`Dismissal distribution across ${totalDismissals} dismissals`}
          className="relative mx-auto size-36 shrink-0 rounded-full"
          style={{
            background: gradient,
          }}
        >
          <div className="absolute inset-6 flex flex-col items-center justify-center rounded-full bg-white text-center">
            <span className="font-heading text-title font-semibold text-ink">
              {formatInteger(totalDismissals)}
            </span>
            <span className="text-[9px] text-muted">dismissals</span>
          </div>
        </div>
        <ul className="min-w-0 flex-1 space-y-2">
          {items.map((item) => (
            <li
              key={item.kind}
              className="flex items-center justify-between gap-3 text-micro"
            >
              <span className="flex min-w-0 items-center gap-2">
                <span
                  className="size-2 shrink-0 rounded-full"
                  style={{
                    backgroundColor: colorByKind.get(item.kind),
                  }}
                />
                <span className="text-ink">{displayDismissalKind(item.kind)}</span>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 text-[8px] ${item.bowler_credited
                      ? 'bg-sand text-olive-slate'
                      : 'bg-subtle text-muted'
                    }`}
                  title={
                    item.bowler_credited
                      ? 'Bowler-credited dismissal'
                      : 'Not credited to the bowler'
                  }
                >
                  {item.bowler_credited ? 'Bowler' : 'Not credited'}
                </span>
              </span>
              <span className="flex shrink-0 items-center gap-3 tabular-nums">
                <span className="text-muted">{formatInteger(item.count)}</span>
                <span className="w-14 text-right font-medium text-ink">
                  {formatSharePercent(item.share)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      </div>
      <p className="mt-4 border-t border-border-subtle pt-3 text-[10px] text-muted">
        Total dismissals: {formatInteger(totalDismissals)} · super-over dismissals are
        excluded by the backend.
      </p>
    </AnalyticsCard>
  )
}

/* ------------------------------------------------------------------ */
/* Historical coverage                                                  */
/* ------------------------------------------------------------------ */

function formatCoverageYear(year: number | null, partial: boolean): string {
  if (year == null) return '—'
  return partial ? `${year} (partial)` : String(year)
}

export function CoverageCard({
  coverage,
}: {
  coverage: HistoricalCoverage | null
}) {
  const start = coverage?.coverage_start_year ?? null
  const end = coverage?.coverage_end_year ?? null
  const partialYears = coverage?.partial_years ?? []
  const endIsPartial = Boolean(coverage?.coverage_end_partial)
  const partialLabel =
    partialYears.length > 0
      ? partialYears.map((year) => `${year}`).join(', ')
      : endIsPartial && end != null
        ? String(end)
        : ''

  return (
    <section
      aria-label="Dataset coverage"
      className="surface-card grid grid-cols-1 gap-4 rounded-panel p-5 sm:grid-cols-3"
    >
      <div>
        <p className="text-micro text-muted">Coverage window</p>
        <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">
          {start != null && end != null
            ? `${formatCoverageYear(start, false)} – ${formatCoverageYear(end, endIsPartial)}`
            : '—'}
        </p>
        <p className="mt-1 text-[9px] text-muted">
          {partialLabel
            ? `${partialLabel} is a partial year — the dataset is complete only through its as-of date.`
            : 'Years reported by the backend coverage block.'}
        </p>
      </div>
      <div>
        <p className="text-micro text-muted">Selected range</p>
        <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">
          {coverage?.first_year != null && coverage?.last_year != null
            ? `${coverage.first_year} – ${coverage.last_year}`
            : '—'}
        </p>
        <p className="mt-1 text-[9px] text-muted">
          Bounds of the returned yearly points.
        </p>
      </div>
      <div>
        <p className="text-micro text-muted">As of</p>
        <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">
          {coverage?.as_of ?? '—'}
        </p>
        <p className="mt-1 text-[9px] text-muted">
          Latest source match date used to flag partial years.
        </p>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Compact summary card                                                 */
/* ------------------------------------------------------------------ */

export function SummaryStat({
  label,
  value,
  description,
}: {
  label: string
  value: string
  description: string
}) {
  return (
    <article className="surface-card rounded-panel p-5">
      <p className="text-micro text-muted">{label}</p>
      <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">
        {value}
      </p>
      <p className="mt-1 text-[9px] text-muted">{description}</p>
    </article>
  )
}

/* ------------------------------------------------------------------ */
/* Re-exported small pieces used by the page                           */
/* ------------------------------------------------------------------ */

export { AnalyticsCard, EmptyChart, ErrorChart, LoadingChart }
