import { useMemo, useState } from 'react'
import type { HistoricalFormat, HistoricalPeriod } from './historicalData'
import {
  benchmarkRows,
  getCountryBaselines,
  getDismissalShares,
  getEconomyByCountry,
  getMean,
  getPhaseRates,
  getRecords,
  getTrendRecords,
  periods,
} from './historicalData'
import HistoricalBenchmarkTable from './components/HistoricalBenchmarkTable'
import {
  CountryBaselineCard,
  DismissalCard,
  EconomyCard,
  PhaseRatesCard,
  TrendCard,
} from './components/HistoricalVisualizations'

interface HistoricalAnalyticsPageProps {
  onNavigate: (page: string) => void
  onViewProfile: (playerName: string) => void
}

const formats: HistoricalFormat[] = ['All Formats', 'Test', 'ODI', 'T20I']

function HistoricalAnalyticsPage({ onNavigate, onViewProfile }: HistoricalAnalyticsPageProps) {
  const [format, setFormat] = useState<HistoricalFormat>('All Formats')
  const [period, setPeriod] = useState<HistoricalPeriod>('2000–2024')
  const [country, setCountry] = useState<string>()
  const [bowlingMetric, setBowlingMetric] = useState<'economy' | 'average'>('economy')

  const records = useMemo(() => getRecords(format, period, country), [format, period, country])
  const trend = useMemo(() => getTrendRecords(format, period, country), [format, period, country])
  const phases = useMemo(() => getPhaseRates(format, period, country), [format, period, country])
  const dismissals = useMemo(() => getDismissalShares(format, period, country), [format, period, country])
  const countryBaselines = useMemo(() => getCountryBaselines(format, period), [format, period])
  const economy = useMemo(() => getEconomyByCountry(format, period, country), [format, period, country])
  const filteredBenchmarks = benchmarkRows.filter(
    (row) =>
      (format === 'All Formats' || row.format === format) &&
      (!country || row.country === country),
  )
  const meanAverage = getMean(records, 'battingAverage')
  const meanStrikeRate = getMean(records, 'strikeRate')

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-52">
          <h1 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
            Historical analytics.
          </h1>
          <p className="mt-1 max-w-2xl text-caption leading-relaxed text-muted">
            Examine long-term scoring eras, format evolution, and venue trends across international cricket.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-start gap-3 sm:justify-end">
          <div role="group" aria-label="Filter by cricket format" className="flex items-center rounded-control border border-border-default bg-white p-0.5">
            {formats.map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={format === item}
                onClick={() => setFormat(item)}
                style={{
                  color: format === item ? 'var(--text-inverse)' : 'var(--text-tertiary)',
                }}
                className={`whitespace-nowrap rounded px-2 py-1.5 text-[9px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  format === item ? 'bg-forest text-white' : 'text-muted hover:bg-sand'
                }`}
              >
                {item}
              </button>
            ))}
          </div>
          <label className="relative">
            <span className="sr-only">Filter by historical period</span>
            <select
              value={period}
              onChange={(event) => setPeriod(event.target.value as HistoricalPeriod)}
              className="control h-8 appearance-none py-1 pl-2.5 pr-7 text-[9px] font-medium text-ink focus-visible:border-sage"
            >
              {periods.map((item) => <option key={item}>{item}</option>)}
            </select>
            <span aria-hidden="true" className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-muted">⌄</span>
          </label>
        </div>
      </section>

      <section aria-label="Historical summary" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <article className="surface-card rounded-panel p-5">
          <p className="text-micro text-muted">Era window</p>
          <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">{period}</p>
          <p className="mt-1 text-[9px] text-muted">5-year analytical sample</p>
        </article>
        <article className="surface-card rounded-panel p-5">
          <p className="text-micro text-muted">Dataset records</p>
          <p className="mt-1 font-heading text-body font-semibold leading-tight text-ink">Not connected</p>
          <p className="mt-1 text-[9px] text-muted">Pending full historical sync</p>
        </article>
        <article className="surface-card rounded-panel p-5">
          <p className="text-micro text-muted">{format === 'All Formats' ? 'Combined batting average' : 'Mean batting average'}</p>
          <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">{records.length ? meanAverage.toFixed(1) : '—'}</p>
          <p className="mt-1 text-[9px] text-muted">{format === 'All Formats' ? 'Mixed formats; not directly comparable' : 'Runs per dismissal · illustrative'}</p>
        </article>
        <article className="surface-card rounded-panel p-5">
          <p className="text-micro text-muted">{format === 'All Formats' ? 'Combined scoring tempo' : 'Mean scoring tempo'}</p>
          <p className="mt-1 font-heading text-title font-semibold leading-tight text-ink">{records.length ? meanStrikeRate.toFixed(1) : '—'}</p>
          <p className="mt-1 text-[9px] text-muted">{format === 'All Formats' ? 'Mixed formats; not directly comparable' : 'Runs per 100 balls · illustrative'}</p>
        </article>
      </section>

      {country && (
        <div className="flex items-center justify-between rounded-control border border-border-default bg-white px-4 py-3 text-caption">
          <span className="text-muted">Filtering historical sample to <strong className="font-medium text-ink">{country}</strong></span>
          <button type="button" onClick={() => setCountry(undefined)} style={{ color: 'var(--color-bronze)' }} className="font-medium hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage">
            Clear country
          </button>
        </div>
      )}

      <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2">
        <TrendCard data={trend} />
        <PhaseRatesCard data={phases} period={period} />
        <CountryBaselineCard
          data={countryBaselines}
          format={format}
          selectedCountry={country}
          onSelectCountry={setCountry}
        />
        <DismissalCard data={dismissals} />
        <EconomyCard data={economy} metric={bowlingMetric} onMetricChange={setBowlingMetric} />
      </div>

      <HistoricalBenchmarkTable
        rows={filteredBenchmarks}
        onNavigate={onNavigate}
        onViewProfile={onViewProfile}
      />
      <p className="px-1 text-[10px] leading-relaxed text-muted">
        All charts and benchmark values on this page are illustrative sample data, not verified historical records or predictions. Test, ODI and T20I filters are format-specific; cross-format views are labelled as combined samples.
      </p>
    </div>
  )
}

export default HistoricalAnalyticsPage
