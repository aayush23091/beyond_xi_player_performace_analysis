import { LayoutGrid, List } from 'lucide-react'
import type { PlayerCategory } from '../../../types/api'
import {
  formatStatisticValue,
  type DirectoryPlayer,
} from '../playerIdentity'

export type StatView = 'Batting' | 'Bowling'
export type DisplayMode = 'List' | 'Grid'

const DASH = '—'

interface PlayerResultsProps {
  players: DirectoryPlayer[]
  totalPlayers: number
  page: number
  pageSize: number
  pageCount: number
  status: 'loading' | 'error' | 'success'
  errorMessage: string
  search: string
  category: PlayerCategory
  displayMode: DisplayMode
  onDisplayModeChange: (mode: DisplayMode) => void
  onPageChange: (page: number) => void
  onPageSizeChange: (size: number) => void
  onRetry: () => void
  onViewProfile: (player: DirectoryPlayer) => void
}

function rankingLabel(category: PlayerCategory): string {
  return category === 'batting' ? 'Runs' : 'Wickets'
}

function rankingMetricLabel(category: PlayerCategory): string {
  return category === 'batting' ? 'Runs' : 'Wickets'
}

function PlayerResults({
  players,
  totalPlayers,
  page,
  pageSize,
  pageCount,
  status,
  errorMessage,
  search,
  category,
  displayMode,
  onDisplayModeChange,
  onPageChange,
  onPageSizeChange,
  onRetry,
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
            {status === 'loading' && 'Loading player directory...'}
            {status === 'error' && 'Could not load the player directory'}
            {status === 'success' &&
              `${totalPlayers} ${totalPlayers === 1 ? 'player' : 'players'} · ranked by ${rankingLabel(category).toLowerCase()}`}
          </p>
        </div>
        <div className="flex items-center justify-between gap-2 sm:shrink-0 sm:justify-end">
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
                className={`flex h-7 items-center gap-1.5 rounded px-2 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${displayMode === mode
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

      {status === 'loading' ? (
        <div
          role="status"
          aria-live="polite"
          className="flex min-h-44 flex-col items-center justify-center gap-2 p-8 text-center"
        >
          <p className="text-caption font-medium text-ink">Loading players...</p>
          <p className="text-micro text-muted">
            Fetching the player directory from the backend.
          </p>
        </div>
      ) : status === 'error' ? (
        <div
          role="alert"
          className="flex flex-col items-center gap-3 p-8 text-center"
        >
          <p className="text-caption font-semibold text-ink">
            Could not load players
          </p>
          <p className="max-w-xl text-caption text-muted">{errorMessage}</p>
          <button
            type="button"
            onClick={onRetry}
            className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Retry
          </button>
        </div>
      ) : players.length === 0 ? (
        <div className="p-8 text-center">
          <p className="text-caption font-medium text-ink">
            {totalPlayers === 0
              ? search.trim()
                ? 'No players match your search.'
                : 'No players are available.'
              : 'No players on this page.'}
          </p>
          <p className="mt-1 text-micro text-muted">
            {totalPlayers === 0
              ? search.trim()
                ? 'Try a different search term.'
                : 'The player directory is currently empty.'
              : 'The directory page is empty. Try returning to the previous page.'}
          </p>
        </div>
      ) : displayMode === 'List' ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[960px] table-fixed text-left text-[0.72rem]">
            <thead className="bg-white text-micro text-muted">
              <tr className="h-10 border-b border-border-subtle">
                <th scope="col" className="w-[5%] px-3 font-medium">
                  #
                </th>
                <th scope="col" className="w-[18%] px-3 font-medium">
                  Player
                </th>
                <th scope="col" className="w-[12%] px-2 font-medium">
                  Country
                </th>
                <th scope="col" className="w-[5%] px-2 text-right font-medium">
                  Age
                </th>
                <th scope="col" className="w-[13%] px-2 font-medium">
                  Role
                </th>
                <th scope="col" className="w-[13%] px-2 font-medium">
                  Batting
                </th>
                <th scope="col" className="w-[13%] px-2 font-medium">
                  Bowling
                </th>
                <th scope="col" className="w-[9%] px-2 text-right font-medium">
                  {rankingMetricLabel(category)}
                </th>
                <th scope="col" className="w-[12%] px-4 text-right font-medium">
                  Profile
                </th>
              </tr>
            </thead>
            <tbody>
              {players.map((player) => (
                <tr
                  key={player.player_id}
                  className="h-12 border-b border-border-subtle last:border-b-0 hover:bg-subtle/70"
                >
                  <td className="px-3 text-muted tabular-nums">
                    {player.rank != null ? `#${player.rank}` : DASH}
                  </td>
                  <th scope="row" className="px-3 font-medium text-ink">
                    <span
                      className="block truncate"
                      title={player.displayName}
                    >
                      {player.displayName}
                    </span>
                    <span
                      className="block truncate text-micro font-normal text-muted"
                      title={player.player_id}
                    >
                      {player.player_id}
                    </span>
                  </th>
                  <td className="truncate px-2 text-muted" title={player.country ?? undefined}>
                    {player.country ?? DASH}
                  </td>
                  <td className="px-2 text-right tabular-nums text-muted">
                    {player.age != null ? player.age : DASH}
                  </td>
                  <td className="truncate px-2 text-muted" title={player.playing_role ?? undefined}>
                    {player.playing_role ?? DASH}
                  </td>
                  <td className="truncate px-2 text-muted" title={player.batting_style ?? undefined}>
                    {player.batting_style ?? DASH}
                  </td>
                  <td className="truncate px-2 text-muted" title={player.bowling_style ?? undefined}>
                    {player.bowling_style ?? DASH}
                  </td>
                  <td className="px-2 text-right font-semibold tabular-nums text-ink">
                    {formatStatisticValue(player.rankingValue ?? null)}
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
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-3 p-4 max-lg:grid-cols-2 max-sm:grid-cols-1">
          {players.map((player) => (
            <article
              key={player.player_id}
              className="rounded-card border border-border-subtle bg-white p-3"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="font-heading text-caption font-semibold text-ink">
                    {player.rank != null && (
                      <span className="mr-1.5 text-micro font-normal text-muted">
                        #{player.rank}
                      </span>
                    )}
                    {player.displayName}
                  </h3>
                  <p className="mt-1 text-micro text-olive-slate">
                    {player.country ?? DASH}
                    {' · '}
                    {player.age != null ? `Age ${player.age}` : DASH}
                  </p>
                  <p className="mt-0.5 truncate text-micro text-muted" title={player.player_id}>
                    {player.player_id}
                  </p>
                </div>
                <span className="shrink-0 text-micro text-muted">
                  {player.source_names.length} source{' '}
                  {player.source_names.length === 1 ? 'name' : 'names'}
                </span>
              </div>
              <dl className="mt-2 space-y-0.5 text-micro">
                <div className="flex justify-between gap-2">
                  <dt className="text-muted">Role</dt>
                  <dd className="truncate text-right text-ink">{player.playing_role ?? DASH}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-muted">Batting</dt>
                  <dd className="truncate text-right text-ink">{player.batting_style ?? DASH}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-muted">Bowling</dt>
                  <dd className="truncate text-right text-ink">{player.bowling_style ?? DASH}</dd>
                </div>
              </dl>
              <div className="mt-3 grid grid-cols-2 gap-3 border-t border-border-subtle pt-2 text-caption">
                <div>
                  <p className="text-micro text-muted">{rankingLabel(category)}</p>
                  <p className="mt-0.5 font-medium tabular-nums text-ink">
                    {formatStatisticValue(player.rankingValue ?? null)}
                  </p>
                </div>
                <div>
                  <p className="text-micro text-muted">Rank</p>
                  <p className="mt-0.5 font-medium tabular-nums text-ink">
                    {player.rank != null ? `#${player.rank}` : DASH}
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
          ))}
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
            {status === 'loading' && 'Loading...'}
            {status === 'error' && 'Request failed'}
            {status === 'success' &&
              (totalPlayers === 0 ? 'No results' : `Page ${page} of ${pageCount}`)}
            {status === 'success' && totalPlayers > 0 && (
              <span className="ml-2">
                ({firstResult}–{lastResult} of {totalPlayers})
              </span>
            )}
          </span>
          <button
            type="button"
            disabled={status !== 'success' || page <= 1}
            onClick={() => onPageChange(page - 1)}
            style={{ color: 'var(--text-tertiary)' }}
            className="control flex h-8 items-center gap-2 px-3 text-caption text-muted disabled:opacity-50"
          >
            <span aria-hidden="true">‹</span> Previous
          </button>
          <button
            type="button"
            disabled={status !== 'success' || page >= pageCount}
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

export default PlayerResults
