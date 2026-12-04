import { useId, useState, type ReactNode } from 'react'
import { ChevronDown } from 'lucide-react'
import type { HistoricalPeriod } from '../historicalData'

interface TrendPoint {
  era: string
  strikeRate: number
  battingAverage: number
}

interface PhasePoint {
  phase: string
  rate: number
}

interface CountryPoint {
  country: string
  rate: number
}

interface DismissalShare {
  type: string
  value: number
  color: string
}

interface EconomyPoint {
  country: string
  paceEconomy: number
  spinEconomy: number
  paceBowlingAverage: number
  spinBowlingAverage: number
}

interface CardProps {
  title: string
  subtitle: string
  children: ReactNode
  className?: string
}

function AnalyticsCard({ title, subtitle, children, className = '' }: CardProps) {
  return (
    <section className={`surface-card min-w-0 rounded-panel p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="font-heading text-body font-semibold leading-tight text-ink">{title}</h2>
          <p className="mt-1 text-micro leading-relaxed text-muted">{subtitle}</p>
        </div>
        <span className="shrink-0 rounded-full bg-sand px-2 py-1 text-[9px] text-muted">
          Illustrative
        </span>
      </div>
      {children}
    </section>
  )
}

function EmptyChart({ label }: { label: string }) {
  return (
    <div className="flex min-h-40 items-center justify-center rounded-control border border-dashed border-border-default px-5 text-center text-caption text-muted">
      {label}
    </div>
  )
}

export function TrendCard({ data }: { data: TrendPoint[] }) {
  const [visible, setVisible] = useState({ strikeRate: true, battingAverage: true })
  const chartId = useId()
  const width = 720
  const height = 220
  const left = 54
  const right = 670
  const top = 30
  const bottom = 175
  const strikeMin = 40
  const strikeMax = 140
  const averageMin = 20
  const averageMax = 60
  const x = (index: number) => left + (index / Math.max(data.length - 1, 1)) * (right - left)
  const yStrike = (value: number) => bottom - ((value - strikeMin) / (strikeMax - strikeMin)) * (bottom - top)
  const yAverage = (value: number) => bottom - ((value - averageMin) / (averageMax - averageMin)) * (bottom - top)
  const pathFor = (metric: 'strikeRate' | 'battingAverage') =>
    data.map((point, index) => {
      const y = metric === 'strikeRate' ? yStrike(point.strikeRate) : yAverage(point.battingAverage)
      return `${index === 0 ? 'M' : 'L'} ${x(index)} ${y}`
    }).join(' ')

  return (
    <AnalyticsCard
      title="Scoring evolution across eras"
      subtitle="Five-year rolling strike rate & batting average · runs per 100 balls / runs per dismissal"
      className="col-span-full"
    >
      <div className="mb-2 flex flex-wrap items-center justify-end gap-x-4 gap-y-2">
        {([
          ['strikeRate', 'Strike Rate', 'var(--color-forest)'],
          ['battingAverage', 'Batting Average', 'var(--color-bronze)'],
        ] as const).map(([key, label, color]) => (
          <button
            key={key}
            type="button"
            aria-pressed={visible[key]}
            onClick={() => setVisible((previous) => ({ ...previous, [key]: !previous[key] }))}
            style={{ color: 'var(--text-tertiary)' }}
            className="inline-flex items-center gap-1.5 text-micro text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <span className="size-2 rounded-full" style={{ backgroundColor: color, opacity: visible[key] ? 1 : 0.3 }} />
            {label}
          </button>
        ))}
      </div>
      {data.length === 0 || (!visible.strikeRate && !visible.battingAverage) ? (
        <EmptyChart label={data.length ? 'Select at least one metric to display the trend.' : 'No illustrative records match these filters.'} />
      ) : (
        <>
          <div className="mb-2 flex justify-between px-1 text-[9px] text-muted">
            <span>Runs / 100 balls</span>
            <span>Runs / dismissal</span>
          </div>
          <svg
            role="img"
            aria-label="Illustrative batting average and strike rate by five-year era"
            viewBox={`0 0 ${width} ${height}`}
            preserveAspectRatio="none"
            className="h-60 w-full"
          >
            <defs>
              <clipPath id={chartId}><rect x={left} y={top} width={right - left} height={bottom - top} /></clipPath>
            </defs>
            {[40, 60, 80, 100, 120, 140].map((tick) => {
              const y = yStrike(tick)
              return (
                <g key={tick}>
                  <line x1={left} x2={right} y1={y} y2={y} stroke="var(--border-subtle)" strokeDasharray="2 4" vectorEffect="non-scaling-stroke" />
                  <text x={left - 10} y={y + 3} textAnchor="end" fill="var(--text-tertiary)" fontSize="9">{tick}</text>
                </g>
              )
            })}
            {[20, 30, 40, 50, 60].map((tick) => {
              const y = yAverage(tick)
              return <text key={tick} x={right + 10} y={y + 3} fill="var(--text-tertiary)" fontSize="9">{tick}</text>
            })}
            <g clipPath={`url(#${chartId})`}>
              {visible.strikeRate && (
                <>
                  <path d={pathFor('strikeRate')} fill="none" stroke="var(--color-forest)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
                  {data.map((point, index) => <circle key={`sr-${point.era}`} cx={x(index)} cy={yStrike(point.strikeRate)} r="3" fill="var(--color-forest)" />)}
                </>
              )}
              {visible.battingAverage && (
                <>
                  <path d={pathFor('battingAverage')} fill="none" stroke="var(--color-bronze)" strokeWidth="2" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
                  {data.map((point, index) => <circle key={`avg-${point.era}`} cx={x(index)} cy={yAverage(point.battingAverage)} r="3" fill="var(--color-bronze)" />)}
                </>
              )}
            </g>
            {data.map((point, index) => (
              <text key={point.era} x={x(index)} y={bottom + 20} textAnchor="middle" fill="var(--text-tertiary)" fontSize="9">{point.era}</text>
            ))}
          </svg>
        </>
      )}
    </AnalyticsCard>
  )
}

export function PhaseRatesCard({ data, period }: { data: PhasePoint[]; period: HistoricalPeriod }) {
  const max = Math.max(...data.map((item) => item.rate), 1)
  return (
    <AnalyticsCard title="Match phase run rates" subtitle="Runs per over by match phase · runs/over">
      {data.length ? (
        <div className="flex h-44 items-end justify-around gap-6 border-b border-border-subtle px-4 pb-3">
          {data.map((point, index) => (
            <div key={point.phase} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
              <span className="text-micro font-medium text-ink">{point.rate.toFixed(1)}</span>
              <div
                role="img"
                aria-label={`${point.phase}: ${point.rate.toFixed(1)} runs per over`}
                className="w-full max-w-12 rounded-t-sm"
                style={{
                  height: `${Math.max((point.rate / max) * 72, 4)}%`,
                  backgroundColor: index === 1 ? 'var(--color-bronze)' : 'var(--color-sage)',
                }}
              />
              <span className="text-micro text-muted">{point.phase}</span>
            </div>
          ))}
        </div>
      ) : <EmptyChart label="No illustrative phase data for this selection." />}
      <p className="mt-3 text-[10px] text-muted">Sample period · {period}</p>
    </AnalyticsCard>
  )
}

export function CountryBaselineCard({
  data,
  format,
  selectedCountry,
  onSelectCountry,
}: {
  data: CountryPoint[]
  format: string
  selectedCountry: string | undefined
  onSelectCountry: (country: string | undefined) => void
}) {
  const max = Math.max(...data.map((item) => item.rate), 1)
  return (
    <AnalyticsCard
      title="Regional scoring baselines"
      subtitle={
        format === 'All Formats'
          ? 'Combined illustrative first-innings score by host · formats not directly comparable'
          : `Illustrative first-innings ${format} score by host · runs`
      }
    >
      <div className="space-y-4">
        {data.map((point, index) => (
          <button
            key={point.country}
            type="button"
            aria-pressed={selectedCountry === point.country}
            onClick={() => onSelectCountry(selectedCountry === point.country ? undefined : point.country)}
            className="group w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            title={`Filter to ${point.country}`}
          >
            <span className="mb-2 flex items-center justify-between gap-2 text-caption">
              <span className={selectedCountry === point.country ? 'font-semibold text-forest' : 'text-ink'}>{point.country}</span>
              <span className="text-muted">{Math.round(point.rate)} runs</span>
            </span>
            <span className="block h-1.5 rounded-full bg-sand">
              <span
                className="block h-full rounded-full transition-[width]"
                style={{
                  width: `${Math.max((point.rate / max) * 100, 8)}%`,
                  backgroundColor: index === 3 ? 'var(--color-bronze)' : 'var(--color-sage)',
                  opacity: selectedCountry && selectedCountry !== point.country ? 0.4 : 1,
                }}
              />
            </span>
          </button>
        ))}
      </div>
      <p className="mt-4 border-t border-border-subtle pt-3 text-[10px] text-muted">
        Select a host to filter the page · sample values only
      </p>
    </AnalyticsCard>
  )
}

export function DismissalCard({ data }: { data: DismissalShare[] }) {
  const total = data.reduce((sum, item) => sum + item.value, 0)
  const stops = data.map((item, index) => {
    const preceding = data.slice(0, index).reduce((sum, previous) => sum + previous.value, 0)
    const start = total ? (preceding / total) * 100 : 0
    const end = total ? ((preceding + item.value) / total) * 100 : 0
    return `${item.color} ${start}% ${end}%`
  })
  return (
    <AnalyticsCard title="Dismissal distribution" subtitle="Share of international wickets by mode">
      {total ? (
        <div className="flex min-h-44 items-center justify-center gap-8">
          <div
            role="img"
            aria-label={`Illustrative dismissal distribution: ${data.map((item) => `${item.type} ${item.value}%`).join(', ')}`}
            className="relative size-32 shrink-0 rounded-full"
            style={{ background: `conic-gradient(${stops.join(', ')})` }}
          >
            <div className="absolute inset-6 flex flex-col items-center justify-center rounded-full bg-white text-center">
              <span className="font-heading text-body font-semibold text-ink">100%</span>
              <span className="text-[9px] text-muted">sample</span>
            </div>
          </div>
          <ul className="min-w-0 space-y-3">
            {data.map((item) => (
              <li key={item.type} className="flex items-center justify-between gap-3 text-micro">
                <span className="flex min-w-0 items-center gap-1.5 text-muted">
                  <span className="size-2 shrink-0 rounded-full" style={{ backgroundColor: item.color }} />
                  <span className="truncate">{item.type}</span>
                </span>
                <span className="font-medium text-ink">{item.value}%</span>
              </li>
            ))}
          </ul>
        </div>
      ) : <EmptyChart label="No illustrative dismissal data for this selection." />}
      <p className="mt-4 border-t border-border-subtle pt-3 text-[10px] text-muted">Aggregated across illustrative multi-format sample</p>
    </AnalyticsCard>
  )
}

export function EconomyCard({
  data,
  metric,
  onMetricChange,
}: {
  data: EconomyPoint[]
  metric: 'economy' | 'average'
  onMetricChange: (metric: 'economy' | 'average') => void
}) {
  const visibleData = data.map((item) => ({
    ...item,
    pace: metric === 'economy' ? item.paceEconomy : item.paceBowlingAverage,
    spin: metric === 'economy' ? item.spinEconomy : item.spinBowlingAverage,
  }))
  const values = visibleData.flatMap((item) => [item.pace, item.spin])
  const max = values.length ? Math.ceil(Math.max(...values) * 10) / 10 + 0.5 : 1
  const min = values.length ? Math.floor(Math.min(...values) * 10) / 10 - 0.5 : 0
  const range = max - min || 1
  return (
    <AnalyticsCard
      title="Pace vs. spin economy"
      subtitle={`${metric === 'economy' ? 'Runs conceded per over' : 'Runs conceded per wicket'} · illustrative`}
    >
      <div className="mb-4 flex items-center justify-between gap-3">
        <label className="sr-only" htmlFor="economy-metric">Comparison metric</label>
        <span className="text-[9px] text-muted">Bowling comparison</span>
        <span className="relative">
          <select
            id="economy-metric"
            value={metric}
            onChange={(event) => onMetricChange(event.target.value as 'economy' | 'average')}
            className="control h-7 appearance-none py-1 pl-2 pr-6 text-[9px] text-ink"
          >
            <option value="economy">Economy</option>
            <option value="average">Bowling average</option>
          </select>
          <ChevronDown aria-hidden="true" size={11} className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-muted" />
        </span>
      </div>
      {visibleData.length ? (
        <div className="relative h-44">
          <div className="absolute bottom-5 left-9 right-0 top-1 border-b border-l border-border-default">
            {[0, 1, 2, 3].map((tick) => (
              <div key={tick} className="absolute inset-x-0 border-t border-dashed border-border-subtle" style={{ bottom: `${(tick / 3) * 100}%` }} />
            ))}
            {visibleData.map((item, index) => {
              const left = visibleData.length === 1 ? 50 : 8 + (index / (visibleData.length - 1)) * 84
              const abbreviation: Record<string, string> = {
                India: 'IND',
                England: 'ENG',
                Australia: 'AUS',
                'South Africa': 'SA',
                'New Zealand': 'NZ',
              }
              return (
                <div key={item.country}>
                  <span title={`${item.country} pace: ${item.pace.toFixed(1)}`} className="absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-forest" style={{ left: `${left}%`, bottom: `${((item.pace - min) / range) * 100}%` }} />
                  <span title={`${item.country} spin: ${item.spin.toFixed(1)}`} className="absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-bronze" style={{ left: `${left}%`, bottom: `${((item.spin - min) / range) * 100}%` }} />
                  <span className="absolute -translate-x-1/2 text-[8px] text-muted" style={{ left: `${left}%`, bottom: '-18px' }}>
                    {abbreviation[item.country]}
                  </span>
                </div>
              )
            })}
          </div>
          <div aria-hidden="true" className="absolute bottom-5 left-0 top-1 w-8 text-[8px] text-muted">
            {[0, 1, 2, 3].map((tick) => (
              <span
                key={tick}
                className="absolute right-1 -translate-y-1/2"
                style={{ bottom: `${(tick / 3) * 100}%` }}
              >
                {(min + (range * tick) / 3).toFixed(1)}
              </span>
            ))}
          </div>
        </div>
      ) : <EmptyChart label="No economy data for this selection." />}
      <div className="mt-8 flex items-center gap-5 border-t border-border-subtle pt-3 text-[10px] text-muted">
        <span className="inline-flex items-center gap-1"><span className="size-2 rounded-full bg-forest" />Pace</span>
        <span className="inline-flex items-center gap-1"><span className="size-2 rounded-full bg-bronze" />Spin</span>
      </div>
    </AnalyticsCard>
  )
}
