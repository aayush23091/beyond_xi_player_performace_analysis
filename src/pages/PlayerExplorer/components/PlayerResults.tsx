import { LayoutGrid, List } from 'lucide-react'
import type { Player } from '../playerData'

export type StatView = 'Batting' | 'Bowling'
export type DisplayMode = 'List' | 'Grid'

interface PlayerResultsProps {
  players: Player[]
  totalPlayers: number
  page: number
  pageSize: number
  pageCount: number
  statView: StatView
  displayMode: DisplayMode
  onStatViewChange: (view: StatView) => void
  onDisplayModeChange: (mode: DisplayMode) => void
  onPageChange: (page: number) => void
  onPageSizeChange: (size: number) => void
  onViewProfile: (player: Player) => void
}

function PlayerResults({
  players,
  totalPlayers,
  page,
  pageSize,
  pageCount,
  statView,
  displayMode,
  onStatViewChange,
  onDisplayModeChange,
  onPageChange,
  onPageSizeChange,
  onViewProfile,
}: PlayerResultsProps) {
  const firstResult = totalPlayers === 0 ? 0 : (page - 1) * pageSize + 1
  const lastResult = Math.min(page * pageSize, totalPlayers)

  return (
    <section className="surface-card overflow-hidden rounded-panel">
      <div className="flex flex-col gap-3 border-b border-border-subtle px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:py-2 max-sm:px-3">
        <div className="flex min-w-0 flex-col gap-0.5 sm:flex-row sm:flex-wrap sm:items-baseline sm:gap-x-2">
          <h2 className="font-heading text-caption font-semibold text-ink">Players</h2>
          <p className="text-micro text-muted">
            Showing {totalPlayers} sample {totalPlayers === 1 ? 'player' : 'players'} ·
            Illustrative sample data
          </p>
        </div>
        <div className="flex items-center justify-between gap-2 sm:shrink-0 sm:justify-end">
          <div
            role="group"
            aria-label="Statistics"
            className="flex items-center rounded-control border border-border-default bg-sand p-1"
          >
            {(['Batting', 'Bowling'] as const).map((view) => (
              <button
                key={view}
                type="button"
                aria-pressed={statView === view}
                onClick={() => onStatViewChange(view)}
                style={{
                  color:
                    statView === view ? 'var(--text-inverse)' : 'var(--text-primary)',
                }}
                className={`h-7 rounded px-3 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  statView === view
                    ? 'bg-forest text-white'
                    : 'text-muted hover:bg-white/70'
                }`}
              >
                {view}
              </button>
            ))}
          </div>
          <div
            role="group"
            aria-label="Display mode"
            className="flex items-center rounded-control border border-border-default bg-sand p-1"
          >
            {(
              [
                { mode: 'List', Icon: List },
                { mode: 'Grid', Icon: LayoutGrid },
              ] as const
            ).map(({ mode, Icon }) => (
              <button
                key={mode}
                type="button"
                aria-label={`${mode} view`}
                aria-pressed={displayMode === mode}
                onClick={() => onDisplayModeChange(mode)}
                style={{
                  color:
                    displayMode === mode
                      ? 'var(--text-inverse)'
                      : 'var(--text-primary)',
                }}
                className={`flex h-7 items-center gap-1.5 rounded px-2 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  displayMode === mode
                    ? 'bg-forest text-white'
                    : 'text-muted hover:bg-white/70'
                }`}
              >
                <Icon aria-hidden="true" size={11} strokeWidth={1.8} />
                <span className="max-sm:sr-only">{mode}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {displayMode === 'List' ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] table-fixed text-left text-[0.72rem]">
            <thead className="bg-white text-micro text-muted">
              <tr className="h-10 border-b border-border-subtle">
                <th scope="col" className="w-[15%] px-4 font-medium">Player</th>
                <th scope="col" className="w-[8%] px-2 font-medium">Country</th>
                <th scope="col" className="w-[11%] px-2 font-medium">Role</th>
                <th scope="col" className="w-[14%] px-2 font-medium">Format</th>
                <th scope="col" className="w-[8%] px-2 text-right font-medium">Matches</th>
                <th scope="col" className="w-[9%] px-2 text-right font-medium">Runs</th>
                {statView === 'Batting' ? (
                  <>
                    <th scope="col" className="w-[12%] px-2 text-right font-medium">
                      Batting Average
                    </th>
                    <th scope="col" className="w-[9%] px-2 text-right font-medium">
                      Strike Rate
                    </th>
                  </>
                ) : (
                  <>
                    <th scope="col" className="w-[12%] px-2 text-right font-medium">
                      Bowling Average
                    </th>
                    <th scope="col" className="w-[9%] px-2 text-right font-medium">
                      Economy
                    </th>
                  </>
                )}
                <th scope="col" className="w-[14%] px-4 text-right font-medium">
                  Profile
                </th>
              </tr>
            </thead>
            <tbody>
              {players.map((player) => (
                <tr
                  key={player.id}
                  className="h-12 border-b border-border-subtle last:border-b-0 hover:bg-subtle/70"
                >
                  <th scope="row" className="truncate px-4 font-medium text-ink">
                    {player.name}
                  </th>
                  <td className="px-2 text-muted">{player.country}</td>
                  <td className="truncate px-2">{player.role}</td>
                  <td className="px-2">
                    <div className="flex flex-wrap gap-1">
                      {player.formats.map((format) => (
                        <span
                          key={format}
                          className="rounded bg-sand px-1 py-px text-[0.58rem] leading-tight text-olive-slate"
                        >
                          {format}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="px-2 text-right tabular-nums">{player.matches}</td>
                  <td className="px-2 text-right tabular-nums">
                    {player.runs.toLocaleString('en-US')}
                  </td>
                  <td className="px-2 text-right font-semibold tabular-nums">
                    {formatStatistic(
                      statView === 'Batting' ? player.battingAverage : player.bowlingAverage,
                    )}
                  </td>
                  <td className="px-2 text-right tabular-nums">
                    {formatStatistic(statView === 'Batting' ? player.strikeRate : player.economy)}
                  </td>
                  <td className="px-4 text-right">
                    <button
                      type="button"
                      onClick={() => onViewProfile(player)}
                      style={{ color: 'var(--color-bronze)' }}
                      className="whitespace-nowrap text-[0.62rem] text-bronze hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                    >
                      View profile <span aria-hidden="true">→</span>
                    </button>
                  </td>
                </tr>
              ))}
              {players.length === 0 && (
                <tr>
                  <td colSpan={9} className="h-20 px-4 text-center text-caption text-muted">
                    No players match these filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-3 p-4 max-lg:grid-cols-2 max-sm:grid-cols-1">
          {players.length > 0 ? (
            players.map((player) => (
              <article
                key={player.id}
                className="rounded-card border border-border-subtle bg-white p-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="font-heading text-caption font-semibold text-ink">
                      {player.name}
                    </h3>
                    <p className="mt-1 text-micro text-muted">
                      {player.country} · {player.role}
                    </p>
                  </div>
                  <span className="text-micro text-muted">{player.matches} matches</span>
                </div>
                <div className="mt-3 flex flex-wrap gap-1">
                  {player.formats.map((format) => (
                    <span
                      key={format}
                      className="rounded bg-sand px-1.5 py-0.5 text-micro text-olive-slate"
                    >
                      {format}
                    </span>
                  ))}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3 border-t border-border-subtle pt-2 text-caption">
                  <div>
                    <p className="text-micro text-muted">Runs</p>
                    <p className="mt-0.5 font-medium tabular-nums">
                      {player.runs.toLocaleString('en-US')}
                    </p>
                  </div>
                  <div>
                    <p className="text-micro text-muted">
                      {statView === 'Batting' ? 'Batting average' : 'Bowling average'}
                    </p>
                    <p className="mt-0.5 font-medium tabular-nums">
                      {formatStatistic(
                        statView === 'Batting'
                          ? player.battingAverage
                          : player.bowlingAverage,
                      )}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onViewProfile(player)}
                  style={{ color: 'var(--color-bronze)' }}
                  className="mt-3 text-micro text-bronze hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                >
                  View profile <span aria-hidden="true">→</span>
                </button>
              </article>
            ))
          ) : (
            <p className="col-span-full py-8 text-center text-caption text-muted">
              No players match these filters.
            </p>
          )}
        </div>
      )}

      <footer className="flex min-h-14 flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-border-subtle px-4 py-3 text-caption text-muted max-sm:px-3">
        <label className="flex items-center gap-2">
          Rows per page:
          <select
            aria-label="Rows per page"
            value={pageSize}
            onChange={(event) => onPageSizeChange(Number(event.target.value))}
            className="control h-8 rounded-control px-2 text-caption text-ink"
          >
            {[5, 10, 20].map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="whitespace-nowrap">
            {totalPlayers === 0 ? 'No results' : `Page ${page} of ${pageCount}`}
            {totalPlayers > 0 && (
              <span className="ml-2">
                ({firstResult}–{lastResult} of {totalPlayers})
              </span>
            )}
          </span>
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
            style={{ color: 'var(--text-tertiary)' }}
            className="control flex h-8 items-center gap-2 px-3 text-caption text-muted disabled:opacity-50"
          >
            <span aria-hidden="true">‹</span> Previous
          </button>
          <button
            type="button"
            disabled={page >= pageCount}
            onClick={() => onPageChange(page + 1)}
            style={{ color: 'var(--text-tertiary)' }}
            className="control flex h-8 items-center gap-2 px-3 text-caption text-muted disabled:opacity-50"
          >
            Next <span aria-hidden="true">›</span>
          </button>
        </div>
      </footer>
    </section>
  )
}

function formatStatistic(value: number | null) {
  return value === null ? '—' : value.toFixed(1)
}

export default PlayerResults
