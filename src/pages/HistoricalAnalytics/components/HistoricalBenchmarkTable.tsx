import { ArrowRight } from 'lucide-react'
import type { BenchmarkRow } from '../historicalData'

interface HistoricalBenchmarkTableProps {
  rows: BenchmarkRow[]
  onNavigate: (page: string) => void
  onViewProfile: (playerName: string) => void
}

function HistoricalBenchmarkTable({
  rows,
  onNavigate,
  onViewProfile,
}: HistoricalBenchmarkTableProps) {
  return (
    <section className="surface-card overflow-hidden rounded-panel">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border-subtle px-5 py-4">
        <div>
          <h2 className="font-heading text-body font-semibold text-ink">Illustrative era benchmarks</h2>
          <p className="mt-1 text-micro text-muted">Representative player milestones from the sample archive · not verified historical records</p>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('Player Explorer')}
          style={{ color: 'var(--color-bronze)' }}
          className="inline-flex items-center gap-1 text-micro font-medium text-bronze hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Explore all players <ArrowRight aria-hidden="true" size={12} />
        </button>
      </div>
      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] border-collapse text-left">
            <thead>
              <tr className="border-b border-border-subtle text-[9px] font-medium text-muted">
                <th scope="col" className="px-5 py-3">Player</th>
                <th scope="col" className="px-4 py-3">Country</th>
                <th scope="col" className="px-4 py-3">Format</th>
                <th scope="col" className="px-4 py-3">Era window</th>
                <th scope="col" className="px-4 py-3">Key metric (sample)</th>
                <th scope="col" className="px-5 py-3 text-right">Profile</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.player} className="border-b border-border-subtle last:border-0">
                  <th scope="row" className="whitespace-nowrap px-5 py-3 text-caption font-medium text-ink">{row.player}</th>
                  <td className="px-4 py-3 text-caption text-muted">{row.country}</td>
                  <td className="px-4 py-3"><span className="rounded bg-sand px-2 py-1 text-micro text-olive-slate">{row.format}</span></td>
                  <td className="px-4 py-3 text-caption text-muted">{row.era}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-caption font-semibold text-ink">{row.value}</td>
                  <td className="px-5 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => onViewProfile(row.player)}
                      style={{ color: 'var(--color-bronze)' }}
                      className="whitespace-nowrap text-[9px] font-medium text-bronze hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                    >
                      View profile →
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="px-5 py-10 text-center text-caption text-muted">No illustrative benchmarks match the selected filters.</p>
      )}
      <p className="border-t border-border-subtle px-5 py-3 text-[10px] text-muted">
        Sample values are placeholders until verified historical datasets are integrated.
      </p>
    </section>
  )
}

export default HistoricalBenchmarkTable
