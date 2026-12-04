import { useMemo, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { illustrativePerformers, type MatchFormat, type Performer } from '../overviewData'
import FormatTabs from './FormatTabs'

type PerformerMetric = 'battingAverage' | 'strikeRate' | 'bowlingAverage' | 'economy'

const performerMetrics: { value: PerformerMetric; label: string; higherIsBetter: boolean }[] = [
  { value: 'battingAverage', label: 'Batting Average', higherIsBetter: true },
  { value: 'strikeRate', label: 'Strike Rate', higherIsBetter: true },
  { value: 'bowlingAverage', label: 'Bowling Average', higherIsBetter: false },
  { value: 'economy', label: 'Economy Rate', higherIsBetter: false },
]

interface TopPerformersProps {
  onNavigate: (page: string) => void
}

function TopPerformers({ onNavigate }: TopPerformersProps) {
  const [format, setFormat] = useState<MatchFormat>('All')
  const [metric, setMetric] = useState<PerformerMetric>('battingAverage')
  const filteredPlayers = useMemo(
    () =>
      illustrativePerformers
        .filter((player) => format === 'All' || player.format === format)
        .sort((first, second) =>
          performerMetrics.find((option) => option.value === metric)?.higherIsBetter
            ? second[metric] - first[metric]
            : first[metric] - second[metric],
        )
        .slice(0, 5),
    [format, metric],
  )
  const metricLabel = performerMetrics.find((option) => option.value === metric)?.label ?? ''

  return (
    <section aria-labelledby="top-performers-title" className="surface-card flex min-w-0 flex-col p-4">
      <div>
        <h2 id="top-performers-title" className="text-body font-medium text-ink">Top Performers</h2>
        <p className="mt-0.5 text-micro text-muted">
          {format === 'All' ? 'All Formats' : format} · Illustrative ranking
        </p>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <FormatTabs value={format} onChange={setFormat} label="Top performers format" />
        <label className="sr-only" htmlFor="performer-metric">Rank performers by</label>
        <select
          id="performer-metric"
          value={metric}
          onChange={(event) => {
            const selectedMetric = performerMetrics.find((option) => option.value === event.target.value)
            if (selectedMetric) setMetric(selectedMetric.value)
          }}
          className="control h-7 max-w-36 px-2 text-micro text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          {performerMetrics.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      </div>
      <div className="mt-3 min-w-0 flex-1 overflow-x-auto rounded-md border border-border-subtle">
        <table className="w-full border-collapse text-left text-micro">
          <thead className="bg-subtle text-muted">
            <tr>
              <th scope="col" className="px-2.5 py-2 font-medium">Player</th>
              <th scope="col" className="px-2 py-2 font-medium">Team</th>
              <th scope="col" className="px-2 py-2 font-medium">Format</th>
              <th scope="col" className="whitespace-nowrap px-2.5 py-2 text-right font-medium">{metricLabel}</th>
            </tr>
          </thead>
          <tbody>
            {filteredPlayers.map((player: Performer, index) => (
              <tr key={player.player} className={index > 0 ? 'border-t border-border-subtle' : undefined}>
                <th scope="row" className="whitespace-nowrap px-2.5 py-2 font-medium text-ink">{player.player}</th>
                <td className="px-2 py-2 text-muted">{player.team}</td>
                <td className="px-2 py-2">
                  <span className="rounded-full bg-sand px-2 py-0.5 text-micro text-olive-slate">{player.format}</span>
                </td>
                <td className="px-2.5 py-2 text-right font-heading text-caption font-semibold text-ink">
                  {player[metric].toFixed(1)}
                </td>
              </tr>
            ))}
            {filteredPlayers.length === 0 && (
              <tr>
                <td colSpan={4} className="px-3 py-5 text-center text-caption text-muted">
                  No illustrative players for this format.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 text-micro text-muted">
        <span>Illustrative sample ranking · not verified statistics</span>
        <button
          type="button"
          onClick={() => onNavigate('Player Explorer')}
          className="inline-flex shrink-0 items-center gap-1 font-medium text-ink hover:text-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          View all players <ArrowRight aria-hidden="true" size={12} />
        </button>
      </div>
    </section>
  )
}

export default TopPerformers
