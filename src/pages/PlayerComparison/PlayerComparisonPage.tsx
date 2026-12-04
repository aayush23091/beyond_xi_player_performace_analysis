import { ArrowLeftRight, ArrowRight, UserRound } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { Player } from '../PlayerExplorer/playerData'
import { players } from '../PlayerExplorer/playerData'
import { getFormatStatistics, type ProfileFormat } from '../PlayerProfile/profileData'
import ComparisonCharts from './components/ComparisonCharts'
import PlayerPicker from './components/PlayerPicker'

type MetricView = 'Batting Metrics' | 'Bowling Metrics'
type ComparisonMetric = {
  label: string
  first: number | null
  second: number | null
  unit?: string
  decimals?: number
  lowerIsBetter?: boolean
}

interface PlayerComparisonPageProps {
  onNavigate: (page: string) => void
}

const formats: ProfileFormat[] = ['Overall Career', 'Test', 'ODI', 'T20I']

function playerMetrics(
  player: Player,
  format: ProfileFormat,
  metricView: MetricView,
): Omit<ComparisonMetric, 'second'>[] {
  const isAvailable = format === 'Overall Career' || player.formats.includes(format)
  const statistics = getFormatStatistics(player, format)
  if (metricView === 'Batting Metrics') {
    return [
      {
        label: 'Matches',
        first: !isAvailable ? null : format === 'Overall Career' ? player.matches : statistics.matches,
        unit: 'matches',
      },
      {
        label: 'Runs',
        first: !isAvailable ? null : format === 'Overall Career' ? player.runs : statistics.runs,
        unit: 'runs',
      },
      {
        label: 'Batting Average',
        first: !isAvailable || player.battingAverage === null ? null : statistics.average,
        unit: 'runs / dismissal',
        decimals: 1,
      },
      {
        label: 'Strike Rate',
        first: !isAvailable || player.strikeRate === null ? null : statistics.strikeRate,
        unit: 'runs / 100 balls',
        decimals: 1,
      },
      { label: 'Centuries', first: isAvailable ? statistics.centuries : null, unit: 'centuries' },
    ]
  }

  return [
    {
      label: 'Matches',
      first: !isAvailable ? null : format === 'Overall Career' ? player.matches : statistics.matches,
      unit: 'matches',
    },
    {
      label: 'Wickets',
      first: !isAvailable || player.wickets === null
          ? null
          : format === 'Overall Career'
            ? player.wickets
            : statistics.wickets,
      unit: 'wickets',
    },
    {
      label: 'Bowling Average',
      first: format === 'Overall Career' && isAvailable ? player.bowlingAverage : null,
      unit: 'runs / wicket',
      decimals: 1,
      lowerIsBetter: true,
    },
    {
      label: 'Economy Rate',
      first: !isAvailable || player.economy === null ? null : statistics.economy,
      unit: 'runs / over',
      decimals: 1,
      lowerIsBetter: true,
    },
  ]
}

function displayValue(value: number | null, decimals = 0) {
  if (value === null || !Number.isFinite(value)) return '—'
  return new Intl.NumberFormat('en', {
    maximumFractionDigits: decimals,
    minimumFractionDigits: decimals,
  }).format(value)
}

function PlayerCard({ player, index }: { player: Player; index: number }) {
  const initials = player.name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)

  return (
    <article className="surface-card flex min-w-0 items-center gap-4 p-4">
      <div
        className={`flex size-10 shrink-0 items-center justify-center rounded-md text-caption font-semibold ${
          index === 0 ? 'bg-forest text-white' : 'bg-sand text-olive-slate'
        }`}
      >
        {initials}
      </div>
      <div className="min-w-0 flex-1">
        <h2 className="truncate font-heading text-body font-medium text-ink">{player.name}</h2>
        <p className="truncate text-micro text-muted">
          {player.country} · {player.role} · {player.formats.join(', ')}
        </p>
      </div>
      <span className="hidden shrink-0 items-center gap-1 text-micro text-bronze sm:inline-flex">
        <UserRound aria-hidden="true" size={12} />
        Profile data
      </span>
    </article>
  )
}

function HeadToHeadTable({
  firstPlayer,
  secondPlayer,
  format,
  metricView,
}: {
  firstPlayer: Player
  secondPlayer: Player
  format: ProfileFormat
  metricView: MetricView
}) {
  const availableFirst = playerMetrics(firstPlayer, format, metricView)
  const availableSecond = playerMetrics(secondPlayer, format, metricView)
  const secondByLabel = new Map(availableSecond.map((metric) => [metric.label, metric.first]))
  const rows: ComparisonMetric[] = availableFirst.map((metric) => ({
    ...metric,
    second: secondByLabel.get(metric.label) ?? null,
  }))
  const maximumByMetric = (metric: ComparisonMetric) =>
    Math.max(metric.first ?? 0, metric.second ?? 0, 1)

  return (
    <section className="surface-card min-w-0 overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
        <div>
          <h2 className="font-heading text-body font-medium text-ink">Head-to-head metrics</h2>
          <p className="text-micro text-muted">
            {format === 'Overall Career' ? 'Overall career' : `${format} format`} {metricView.toLocaleLowerCase()} comparison · illustrative sample data
          </p>
        </div>
        <div className="flex flex-wrap gap-3 text-micro text-muted">
          {[firstPlayer, secondPlayer].map((player, index) => (
            <span key={player.id} className="inline-flex items-center gap-1">
              <span className="size-1.5 rounded-full" style={{ backgroundColor: index === 0 ? 'var(--color-sage)' : 'var(--color-bronze)' }} />
              {player.name}
            </span>
          ))}
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="border-t border-border-subtle px-4 py-5 text-caption text-muted">
          Neither player has recorded appearances in this format.
        </p>
      ) : (
        <>
          <div className="grid grid-cols-[minmax(5rem,1fr)_minmax(3.5rem,.7fr)_minmax(5rem,1.3fr)_minmax(3.5rem,.7fr)] items-center gap-3 border-y border-border-subtle bg-subtle px-5 py-3 text-micro font-medium text-muted max-sm:grid-cols-[minmax(5rem,1fr)_minmax(3.5rem,.7fr)_minmax(4rem,1fr)_minmax(3.5rem,.7fr)]">
            <span>Metric</span>
            <span className="text-right">{firstPlayer.name}</span>
            <span className="text-center">Relative differential</span>
            <span className="text-right">{secondPlayer.name}</span>
          </div>
          <div>
            {rows.map((metric) => {
              const max = maximumByMetric(metric)
              const firstWidth = metric.first === null ? 0 : (metric.first / max) * 50
              const secondWidth = metric.second === null ? 0 : (metric.second / max) * 50
              const firstWins =
                metric.first !== null &&
                metric.second !== null &&
                (metric.lowerIsBetter ? metric.first < metric.second : metric.first > metric.second)
              const secondWins =
                metric.first !== null &&
                metric.second !== null &&
                (metric.lowerIsBetter ? metric.second < metric.first : metric.second > metric.first)

              return (
                <div
                  key={metric.label}
                  className="grid grid-cols-[minmax(5rem,1fr)_minmax(3.5rem,.7fr)_minmax(5rem,1.3fr)_minmax(3.5rem,.7fr)] items-center gap-3 border-b border-border-subtle px-5 py-3 text-caption last:border-b-0 max-sm:grid-cols-[minmax(5rem,1fr)_minmax(3.5rem,.7fr)_minmax(4rem,1fr)_minmax(3.5rem,.7fr)]"
                  title={metric.unit}
                >
                  <span className="min-w-0 text-ink">
                    {metric.label}
                    {metric.lowerIsBetter && <span className="ml-1 text-micro text-muted">(lower better)</span>}
                    {metric.unit && (
                      <span className="mt-0.5 block text-micro text-muted">{metric.unit}</span>
                    )}
                  </span>
                  <span className={`text-right font-medium ${firstWins ? 'text-olive-slate' : 'text-ink'}`}>
                    {displayValue(metric.first, metric.decimals)}
                  </span>
                  <div
                    className="flex h-2 overflow-hidden rounded-full bg-sand"
                    aria-label={`${metric.label}: ${firstPlayer.name} ${displayValue(metric.first, metric.decimals)}, ${secondPlayer.name} ${displayValue(metric.second, metric.decimals)}`}
                  >
                    {metric.first !== null && (
                      <span className="h-full" style={{ width: `${firstWidth}%`, backgroundColor: 'var(--color-sage)' }} />
                    )}
                    {metric.second !== null && (
                      <span className="h-full" style={{ width: `${secondWidth}%`, backgroundColor: 'var(--color-bronze)' }} />
                    )}
                  </div>
                  <span className={`text-right font-medium ${secondWins ? 'text-bronze' : 'text-ink'}`}>
                    {displayValue(metric.second, metric.decimals)}
                  </span>
                </div>
              )
            })}
          </div>
        </>
      )}
      <p className="border-t border-border-subtle px-5 py-3 text-micro text-muted">
        Bars are scaled within each metric. {metricView === 'Bowling Metrics' && 'Lower is better for average and economy rate.'}
        {format !== 'Overall Career' && ' Format-level values are illustrative estimates.'}
        {metricView === 'Bowling Metrics' && format !== 'Overall Career' && ' Bowling average breakdown is unavailable.'}
      </p>
    </section>
  )
}

function PlayerComparisonPage({ onNavigate }: PlayerComparisonPageProps) {
  const defaultFirst = players[0]
  const defaultSecond = players.find((player) => player.id !== defaultFirst.id) ?? defaultFirst
  const [firstPlayerId, setFirstPlayerId] = useState(defaultFirst.id)
  const [secondPlayerId, setSecondPlayerId] = useState(defaultSecond.id)
  const [format, setFormat] = useState<ProfileFormat>('Overall Career')
  const [metricView, setMetricView] = useState<MetricView>('Batting Metrics')
  const selectedPlayers = useMemo<[Player, Player]>(
    () => [
      players.find((player) => player.id === firstPlayerId) ?? defaultFirst,
      players.find((player) => player.id === secondPlayerId) ?? defaultSecond,
    ],
    [defaultFirst, defaultSecond, firstPlayerId, secondPlayerId],
  )
  const [firstPlayer, secondPlayer] = selectedPlayers

  function swapPlayers() {
    setFirstPlayerId(secondPlayer.id)
    setSecondPlayerId(firstPlayer.id)
  }

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-5">
      <div>
        <h2 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
          Compare players.
        </h2>
        <p className="mt-1 max-w-2xl text-caption text-olive-slate">
          Evaluate international cricketers side by side across compatible formats and career metrics.
        </p>
      </div>

      <section aria-label="Select players and comparison options" className="surface-card p-5">
        <div className="flex items-end gap-4 max-sm:flex-col max-sm:items-stretch">
          <PlayerPicker
            label="Player A"
            player={firstPlayer}
            players={players}
            excludedPlayerId={secondPlayer.id}
            onSelect={(player) => setFirstPlayerId(player.id)}
          />
          <button
            type="button"
            onClick={swapPlayers}
            aria-label="Swap selected players"
            title="Swap players"
            className="control mb-px flex size-9 shrink-0 items-center justify-center text-muted hover:bg-subtle hover:text-ink max-sm:self-center"
          >
            <ArrowLeftRight aria-hidden="true" size={15} />
          </button>
          <PlayerPicker
            label="Player B"
            player={secondPlayer}
            players={players}
            excludedPlayerId={firstPlayer.id}
            onSelect={(player) => setSecondPlayerId(player.id)}
          />
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4">
          <div className="inline-flex rounded-control bg-sand p-1" aria-label="Comparison format">
            {formats.map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={format === item}
                onClick={() => setFormat(item)}
                style={{ color: format === item ? 'var(--text-inverse)' : 'var(--text-primary)' }}
                className={`rounded px-2.5 py-1 text-micro transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  format === item
                    ? 'bg-forest text-white shadow-sm'
                    : 'text-ink hover:bg-white/60'
                }`}
              >
                {item}
              </button>
            ))}
          </div>
          <div className="inline-flex rounded-control bg-sand p-1" aria-label="Metric type">
            {(['Batting Metrics', 'Bowling Metrics'] as const).map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={metricView === item}
                onClick={() => setMetricView(item)}
                style={{ color: metricView === item ? 'var(--text-inverse)' : 'var(--text-primary)' }}
                className={`rounded px-2.5 py-1 text-micro transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  metricView === item
                    ? 'bg-forest text-white shadow-sm'
                    : 'text-ink hover:bg-white/60'
                }`}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
      </section>

      <div className="grid min-w-0 grid-cols-1 gap-5 sm:grid-cols-2">
        <PlayerCard player={firstPlayer} index={0} />
        <PlayerCard player={secondPlayer} index={1} />
      </div>

      <HeadToHeadTable
        firstPlayer={firstPlayer}
        secondPlayer={secondPlayer}
        format={format}
        metricView={metricView}
      />

      <ComparisonCharts players={selectedPlayers} format={format} metricView={metricView} />

      <section className="flex flex-wrap items-center justify-between gap-4 rounded-panel bg-forest px-5 py-4 text-white">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-heading text-body font-medium">Predictive modelling</h2>
            <span className="rounded-control border border-white/20 px-2 py-0.5 text-micro text-white/75">
              Development — model training pending
            </span>
          </div>
          <p className="mt-1 max-w-2xl text-caption text-white/70">
            Explore machine-learning projections for individual players or return to the full directory.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('Player Explorer')}
            className="inline-flex h-9 items-center gap-2 rounded-control border border-white/20 px-3 text-caption text-white transition-colors hover:bg-white/10"
          >
            Back to Player Explorer
          </button>
          <button
            type="button"
            onClick={() => onNavigate('Performance Prediction')}
            className="inline-flex h-9 items-center gap-2 rounded-control bg-bronze px-3 text-caption font-medium text-forest transition-colors hover:bg-bronze/90"
          >
            Explore Predictions <ArrowRight aria-hidden="true" size={14} />
          </button>
        </div>
      </section>
    </div>
  )
}

export default PlayerComparisonPage
