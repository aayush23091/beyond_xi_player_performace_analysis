import { useMemo, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import type { OverviewResponse } from '../../../types/api'
import { formatMetricNumber } from '../overviewData'

type PerformerView = 'scorers' | 'wicket_takers'

interface TopPerformersProps {
  overview: OverviewResponse | null
  onNavigate: (page: string) => void
}

function TopPerformers({ overview, onNavigate }: TopPerformersProps) {
  const [view, setView] = useState<PerformerView>('scorers')

  const rows = useMemo(() => {
    if (!overview) return []
    return view === 'scorers'
      ? overview.top_scorers.map((player) => ({
        key: player.player_id,
        playerId: player.player_id,
        name: player.name ?? player.player_id,
        value: formatMetricNumber(player.runs),
      }))
      : overview.top_wicket_takers.map((player) => ({
        key: player.player_id,
        playerId: player.player_id,
        name: player.name ?? player.player_id,
        value: formatMetricNumber(player.wickets),
      }))
  }, [overview, view])

  const selectedIsScorers = view === 'scorers'
  const metricLabel = selectedIsScorers ? 'Runs' : 'Wickets'

  return (
    <section aria-labelledby="top-performers-title" className="surface-card flex min-w-0 flex-col p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="top-performers-title" className="text-body font-medium text-ink">Top Performers</h2>
          <p className="mt-0.5 text-micro text-muted">Overall Career Rankings</p>
        </div>
        <div>
          <label className="sr-only" htmlFor="performer-view">Rank performers by</label>
          <select
            id="performer-view"
            value={view}
            onChange={(event) => setView(event.target.value as PerformerView)}
            className="control h-7 max-w-36 px-2 text-micro text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <option value="scorers">Runs</option>
            <option value="wicket_takers">Wickets</option>
          </select>
        </div>
      </div>
      <div className="mt-3 min-w-0 flex-1 overflow-x-auto rounded-md border border-border-subtle">
        <table className="w-full border-collapse text-left text-micro">
          <thead className="bg-subtle text-muted">
            <tr>
              <th scope="col" className="px-2.5 py-2 font-medium">Player</th>
              <th scope="col" className="whitespace-nowrap px-2.5 py-2 text-right font-medium">{metricLabel}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={row.key} className={index > 0 ? 'border-t border-border-subtle' : undefined}>
                <th scope="row" className="whitespace-nowrap px-2.5 py-2 font-medium text-ink" title={row.playerId}>
                  {row.name}
                </th>
                <td className="px-2.5 py-2 text-right font-heading text-caption font-semibold text-ink">
                  {row.value}
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={2} className="px-3 py-5 text-center text-caption text-muted">
                  No performers are available.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 text-micro text-muted">
        <span>Overall career totals from the overview API</span>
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
