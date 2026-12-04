import {
  ArrowLeftRight,
  ArrowRight,
  ChartNoAxesCombined,
  Sparkles,
} from 'lucide-react'
import { useState } from 'react'
import type { Player } from '../PlayerExplorer/playerData'
import PlayerTrendChart from './components/PlayerTrendChart'
import {
  getBreakdownStatistics,
  getFormatStatistics,
  type ProfileFormat,
  type ProfileMetric,
} from './profileData'

interface PlayerProfilePageProps {
  player: Player
  onNavigate: (page: string) => void
}

const formats: ProfileFormat[] = ['Overall Career', 'Test', 'ODI', 'T20I']
const metrics: ProfileMetric[] = ['Average', 'Strike Rate', 'Runs']

function PlayerProfilePage({ player, onNavigate }: PlayerProfilePageProps) {
  const [format, setFormat] = useState<ProfileFormat>('Overall Career')
  const [metric, setMetric] = useState<ProfileMetric>('Average')
  const stats = getFormatStatistics(player, format)
  const breakdown = getBreakdownStatistics(player)
  const initials = player.name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)

  const cards = [
    { label: 'Matches', value: stats.matches.toLocaleString('en-US'), detail: 'Illustrative sample' },
    { label: 'Runs', value: stats.runs.toLocaleString('en-US'), detail: 'Illustrative sample' },
    { label: 'Batting Average', value: stats.average.toFixed(1), detail: 'Runs per dismissal' },
    { label: 'Strike Rate', value: stats.strikeRate.toFixed(1), detail: 'Runs per 100 balls' },
    { label: 'Centuries', value: String(stats.centuries), detail: '100+ run innings' },
    { label: 'Highest Score', value: stats.highestScore, detail: 'Best single innings' },
  ]

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <section
        aria-label={`${player.name} player profile`}
        className="surface-card flex flex-wrap items-center justify-between gap-4 rounded-panel p-4"
      >
        <div className="flex min-w-0 items-center gap-3">
          <div
            aria-hidden="true"
            className="flex size-14 shrink-0 flex-col items-center justify-center rounded-md bg-forest font-heading text-caption font-semibold leading-tight text-white"
          >
            <span>{initials}</span>
            <span className="mt-0.5 text-micro font-normal text-white/70">{player.country}</span>
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-heading text-title font-semibold leading-tight tracking-tight text-ink">
                {player.name}
              </h2>
              <span className="whitespace-nowrap rounded bg-sand px-2 py-1 text-micro text-muted">
                Illustrative sample profile
              </span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-olive-slate">
              <span>{player.country}</span>
              <span>{player.role}</span>
              <span>Right-hand bat</span>
              <span className="flex gap-1">
                {player.formats.map((item) => (
                  <span key={item} className="rounded bg-sand px-1.5 py-0.5">{item}</span>
                ))}
              </span>
            </div>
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

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="group"
          aria-label="Career format"
          className="inline-flex h-8 items-center rounded-control border border-border-default bg-white p-1"
        >
          {formats.map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={format === item}
              onClick={() => setFormat(item)}
              style={{
                color: format === item ? 'var(--text-inverse)' : undefined,
              }}
              className={`h-full rounded px-3 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                format === item ? 'bg-forest text-white' : 'text-ink hover:bg-sand'
              }`}
            >
              {item}
            </button>
          ))}
        </div>
        <p className="text-micro text-muted">
          Historical stats · Illustrative sample
        </p>
      </div>

      <section aria-label="Career statistics" className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {cards.map(({ label, value, detail }) => (
          <article key={label} className="surface-card min-w-0 rounded-card p-3">
            <p className="text-micro text-muted">{label}</p>
            <p className="mt-1 font-heading text-title font-semibold leading-tight tabular-nums text-ink">
              {value}
            </p>
            <p className="mt-1 text-micro text-muted">{detail}</p>
          </article>
        ))}
      </section>

      <section aria-labelledby="batting-analytics-title" className="surface-card rounded-panel p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 id="batting-analytics-title" className="text-caption font-medium text-ink">
              Batting analytics
            </h2>
            <p className="mt-1 text-micro text-muted">
              Historical batting average trajectory by year · Illustrative sample data
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Chart metric" className="inline-flex rounded-control border border-border-default bg-sand p-1">
              {metrics.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-pressed={metric === item}
                  onClick={() => setMetric(item)}
                  style={{
                    color: metric === item ? 'var(--text-inverse)' : undefined,
                  }}
                  className={`rounded px-2 py-1 text-micro ${
                    metric === item ? 'bg-forest text-white' : 'text-ink hover:bg-white/70'
                  }`}
                >
                  {item}
                </button>
              ))}
            </div>
            <span className="rounded-control border border-border-default px-2 py-1 text-micro text-ink">
              Last 5 Years (2020–2024)
            </span>
          </div>
        </div>
        <div className="mt-3 flex items-center justify-between border-t border-border-subtle pt-2 text-micro text-olive-slate">
          <span className="flex items-center gap-1.5">
            <span aria-hidden="true" className="h-px w-3 bg-sage" />
            {metric === 'Average' ? 'Batting Average (Runs / Dismissal)' : metric === 'Strike Rate' ? 'Strike Rate (Runs / 100 balls)' : 'Runs scored'}
          </span>
          <span>Illustrative sample values</span>
        </div>
        <div className="mt-2 h-64">
          <PlayerTrendChart
            data={stats.trend}
            metric={metric}
            label={`Illustrative ${format} ${metric.toLowerCase()} trend from 2020 through 2024`}
          />
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section aria-labelledby="format-breakdown-title" className="surface-card rounded-panel p-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 id="format-breakdown-title" className="text-body font-medium text-ink">Format breakdown</h2>
              <p className="mt-1 text-micro text-muted">Runs and batting average by international format</p>
            </div>
            <span className="text-micro text-muted">Illustrative sample</span>
          </div>
          <div className="mt-4 space-y-4">
            {breakdown.map(({ format: item, runs, average }) => {
              const share = Math.max(18, (runs / Math.max(...breakdown.map((row) => row.runs))) * 100)
              return (
                <div key={item}>
                  <div className="mb-2 flex items-center justify-between gap-2 text-caption">
                    <span className="font-medium text-ink">{item}</span>
                    <span className="text-muted">{runs.toLocaleString('en-US')} runs <span className="ml-2 text-bronze">Avg {average.toFixed(1)}</span></span>
                  </div>
                  <div className="h-2 rounded-full bg-sand">
                    <div className="h-full rounded-full bg-sage" style={{ width: `${share}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
          <p className="mt-4 border-t border-border-subtle pt-3 text-micro text-muted">
            Bar scale represents cumulative format runs
          </p>
        </section>

        <section aria-labelledby="conditions-title" className="surface-card rounded-panel p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h2 id="conditions-title" className="text-body font-medium text-ink">Conditions &amp; recent form</h2>
              <p className="mt-1 text-micro text-muted">Home vs. away split and recent innings trend</p>
            </div>
            <span className="text-micro text-muted">Illustrative sample</span>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {[
              { label: 'Home', value: `${stats.homeAverage.toFixed(1)} avg`, runs: '12,480 runs' },
              { label: 'Away / Neutral', value: `${stats.awayAverage.toFixed(1)} avg`, runs: '14,654 runs' },
            ].map((item) => (
              <div key={item.label} className="rounded-card border border-border-subtle bg-subtle/50 p-3">
                <p className="text-micro text-muted">{item.label}</p>
                <p className="mt-1 font-heading text-body font-semibold text-ink">{item.value}</p>
                <p className="text-micro text-muted">{item.runs}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-center justify-between gap-2 text-micro text-muted">
            <span>Last 5 innings (illustrative)</span>
            <span>Recent mean: {Math.round(stats.recentForm.reduce((sum, score) => sum + score, 0) / stats.recentForm.length)}</span>
          </div>
          <div className="mt-2 grid grid-cols-5 gap-2">
            {stats.recentForm.map((score, index) => (
              <span
                key={`${score}-${index}`}
                className={`rounded border border-border-default py-2 text-center text-caption font-medium tabular-nums ${
                  index === 2 ? 'bg-forest text-white' : 'bg-sand text-ink'
                }`}
              >
                {score}{index === 2 ? '*' : ''}
              </span>
            ))}
          </div>
        </section>
      </div>

      <section aria-label="Bowling statistics" className="surface-card flex flex-wrap items-center justify-between gap-4 rounded-panel p-4">
        <div className="min-w-52 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-caption font-medium text-ink">Bowling statistics</h2>
            <span className="rounded bg-sand px-2 py-1 text-micro text-muted">
              Part-time / occasional bowler
            </span>
          </div>
          <p className="mt-1 text-micro text-muted">
            Limited sample available for this primary batter. Only recorded bowling appearances are shown.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-6">
          {[
            ['Wickets', String(stats.wickets)],
            ['Economy', stats.economy.toFixed(2)],
            ['Role Scope', 'Occasional relief overs'],
          ].map(([label, value]) => (
            <div key={label}>
              <p className="text-micro text-muted">{label}</p>
              <p className="text-caption font-medium text-ink">{value}</p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="performance-insights-title">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 id="performance-insights-title" className="text-body font-medium text-ink">Performance insights</h2>
          <p className="text-micro text-muted">Derived from historical split patterns (illustrative)</p>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {[
            {
              title: 'Strengths',
              color: 'bg-sage',
              text: 'Strong ODI run-chase conversion and middle-over strike rotation against spin (illustrative split).',
            },
            {
              title: 'Weaknesses',
              color: 'bg-bronze',
              text: 'More early dismissals outside off-stump against new-ball seam in away Tests (illustrative).',
            },
            {
              title: 'Performance patterns',
              color: 'bg-forest',
              text: 'Tempo scales across formats with lower boundary reliance in overs 11–35 (illustrative).',
            },
          ].map((item) => (
            <article key={item.title} className="surface-card rounded-card p-4">
              <h3 className="flex items-center gap-2 text-caption font-semibold text-ink">
                <span aria-hidden="true" className={`size-2 rounded-full ${item.color}`} />
                {item.title}
              </h3>
              <p className="mt-2 text-caption leading-relaxed text-olive-slate">{item.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section aria-labelledby="continue-analysis-title" className="rounded-panel bg-forest p-5 text-white">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h2 id="continue-analysis-title" className="text-caption font-medium">Continue analysis</h2>
            <p className="mt-2 inline-flex rounded border border-white/15 bg-white/5 px-2 py-1 text-micro text-white/75">
              ML Pipeline: Development — Model training pending
            </p>
            <p className="mt-2 max-w-xl text-caption leading-relaxed text-white/70">
              Historical records are separate from predictive outputs. Compare peers or preview planned ML projections.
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
    </div>
  )
}

export default PlayerProfilePage
