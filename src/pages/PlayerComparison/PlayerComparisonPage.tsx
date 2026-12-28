import { ArrowLeftRight, ArrowRight, UserRound } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { getPlayerComparison } from '../../services/playerComparison'
import { getPlayerDirectory } from '../../services/players'
import type {
  PlayerComparisonEntry,
  PlayerComparisonResponse,
  PlayerFormat,
} from '../../types/api'
import { buildPlayerColorMap } from './playerColors'
import ComparisonCharts from './components/ComparisonCharts'
import PlayerPicker, { type ComparisonPlayerOption } from './components/PlayerPicker'
import PlayerRecommendations from './components/PlayerRecommendations'
import {
  normalizeContextPlayerId,
  resolveContextPlayer,
  toComparisonPlayerOption,
} from './playerContext'

type MetricView = 'Batting Metrics' | 'Bowling Metrics' | 'Fielding Metrics'
type LoadStatus = 'loading' | 'success' | 'error'

interface PlayerComparisonPageProps {
  onNavigate: (page: string) => void
  /** Optional canonical player_id supplied by a contextual entry point (e.g. Player Profile → Compare). */
  initialPlayerId?: string | null
}

interface ContextPlayerState {
  /** The contextual id this state was resolved for, so a new id re-resolves. */
  key: string
  status: 'resolved' | 'invalid' | 'error'
  option: ComparisonPlayerOption | null
  error?: unknown
}

const formats: { label: string; value: PlayerFormat }[] = [
  { label: 'Overall Career', value: 'all' },
  { label: 'Test', value: 'test' },
  { label: 'ODI', value: 'odi' },
  { label: 'T20I', value: 't20i' },
]

const MIN_PLAYERS = 2
const MAX_PLAYERS = 5

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 404) return 'One or more selected players could not be found.'
    if (error.status === 422) return 'The comparison request was rejected. Check the selected players and format.'
    if (error.status === 503) return 'Player comparison data is temporarily unavailable. Please try again.'
    return `Could not load comparison data (HTTP ${error.status}).`
  }
  if (error instanceof NetworkError) return 'Network error. Check your connection and try again.'
  if (error instanceof TimeoutError) return 'The comparison request timed out. Please try again.'
  return error instanceof Error
    ? error.message || 'Could not load comparison data. Please try again.'
    : 'Could not load comparison data. Please try again.'
}

function displayValue(value: number | null, decimals = 0): string {
  if (value === null || !Number.isFinite(value)) return '—'
  return new Intl.NumberFormat('en', {
    maximumFractionDigits: decimals,
    minimumFractionDigits: decimals,
  }).format(value)
}

function initialsFor(name: string): string {
  return name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()
}

function PlayerCard({
  player,
  option,
  color,
}: {
  player: PlayerComparisonEntry
  option: ComparisonPlayerOption | undefined
  color: string
}) {
  const name = player.name ?? option?.displayName ?? player.player_id
  return (
    <article className="surface-card flex min-w-0 items-center gap-4 p-4">
      <div
        className="flex size-10 shrink-0 items-center justify-center rounded-md text-caption font-semibold text-white"
        style={{ backgroundColor: color }}
      >
        {initialsFor(name) || '—'}
      </div>
      <div className="min-w-0 flex-1">
        <h2 className="truncate font-heading text-body font-medium text-ink">{name}</h2>
        <p className="truncate text-micro text-muted">
          {player.player_id} · {player.batting.matches === null ? 'Matches unavailable' : `${displayValue(player.batting.matches)} matches`}
        </p>
      </div>
      <span className="hidden shrink-0 items-center gap-1 text-micro text-bronze sm:inline-flex">
        <UserRound aria-hidden="true" size={12} />
        Overview API
      </span>
    </article>
  )
}

function completenessLabel(value: boolean | null): string {
  if (value === null) return 'Unavailable'
  return value ? 'Complete' : 'Incomplete'
}

function HeadToHeadTable({
  players,
  metricView,
}: {
  players: PlayerComparisonEntry[]
  metricView: MetricView
}) {
  const rows = metricView === 'Batting Metrics'
    ? [
      { label: 'Matches', get: (p: PlayerComparisonEntry) => p.batting.matches },
      { label: 'Innings', get: (p: PlayerComparisonEntry) => p.batting.innings },
      { label: 'Runs', get: (p: PlayerComparisonEntry) => p.batting.runs },
      { label: 'Average', get: (p: PlayerComparisonEntry) => p.batting.average, decimals: 1 },
      { label: 'Strike Rate', get: (p: PlayerComparisonEntry) => p.batting.strike_rate, decimals: 1 },
      { label: 'Highest Score', get: (p: PlayerComparisonEntry) => p.batting.highest_score },
      { label: 'Hundreds', get: (p: PlayerComparisonEntry) => p.batting.hundreds },
      { label: 'Fifties', get: (p: PlayerComparisonEntry) => p.batting.fifties },
      { label: 'Fours', get: (p: PlayerComparisonEntry) => p.batting.fours },
      { label: 'Sixes', get: (p: PlayerComparisonEntry) => p.batting.sixes },
    ]
    : metricView === 'Bowling Metrics'
      ? [
        { label: 'Matches', get: (p: PlayerComparisonEntry) => p.bowling.matches },
        { label: 'Innings', get: (p: PlayerComparisonEntry) => p.bowling.innings },
        { label: 'Balls Bowled', get: (p: PlayerComparisonEntry) => p.bowling.balls_bowled },
        { label: 'Runs Conceded', get: (p: PlayerComparisonEntry) => p.bowling.runs_conceded },
        { label: 'Wickets', get: (p: PlayerComparisonEntry) => p.bowling.wickets },
        { label: 'Average', get: (p: PlayerComparisonEntry) => p.bowling.average, decimals: 1 },
        { label: 'Economy Rate', get: (p: PlayerComparisonEntry) => p.bowling.economy, decimals: 1 },
        { label: 'Strike Rate', get: (p: PlayerComparisonEntry) => p.bowling.strike_rate, decimals: 1 },
      ]
      : [
        { label: 'Catches', get: (p: PlayerComparisonEntry) => p.fielding.catches },
        { label: 'Run Outs', get: (p: PlayerComparisonEntry) => p.fielding.run_outs },
        { label: 'Stumpings', get: (p: PlayerComparisonEntry) => p.fielding.stumpings },
      ]

  return (
    <section className="surface-card min-w-0 overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
        <div>
          <h2 className="font-heading text-body font-medium text-ink">Head-to-head metrics</h2>
          <p className="text-micro text-muted">
            {metricView} · values from the comparison API
          </p>
        </div>
      </div>
      {players.length === 0 ? (
        <p className="border-t border-border-subtle px-4 py-5 text-caption text-muted">
          No players are available for comparison.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[42rem] border-collapse text-left text-caption">
            <thead className="border-y border-border-subtle bg-subtle text-micro text-muted">
              <tr>
                <th scope="col" className="px-5 py-3 font-medium">Metric</th>
                {players.map((player) => (
                  <th key={player.player_id} scope="col" className="px-3 py-3 text-right font-medium">
                    {player.name ?? player.player_id}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label} className="border-b border-border-subtle last:border-b-0">
                  <th scope="row" className="px-5 py-3 font-medium text-ink">{row.label}</th>
                  {players.map((player) => (
                    <td key={`${row.label}-${player.player_id}`} className="px-3 py-3 text-right tabular-nums text-ink">
                      {displayValue(row.get(player), row.decimals ?? 0)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex flex-wrap gap-x-5 gap-y-1 border-t border-border-subtle px-5 py-3 text-micro text-muted">
        {players.map((player) => (
          <span key={player.player_id}>
            {player.name ?? player.player_id}: batting runs {completenessLabel(player.completeness.batting_runs_complete)}, bowling wickets {completenessLabel(player.completeness.bowling_wickets_complete)}
          </span>
        ))}
      </div>
    </section>
  )
}

function PlayerComparisonPage({
  onNavigate,
  initialPlayerId = null,
}: PlayerComparisonPageProps) {
  const contextPlayerId = normalizeContextPlayerId(initialPlayerId)
  const [selectedOptions, setSelectedOptions] = useState<ComparisonPlayerOption[]>([])
  const [directoryStatus, setDirectoryStatus] = useState<LoadStatus>('loading')
  const [directoryError, setDirectoryError] = useState<unknown>(null)
  const [contextPlayer, setContextPlayer] = useState<ContextPlayerState | null>(null)
  const [contextRetryToken, setContextRetryToken] = useState(0)
  const [format, setFormat] = useState<PlayerFormat>('all')
  const [metricView, setMetricView] = useState<MetricView>('Batting Metrics')
  const [comparisonState, setComparisonState] = useState<{
    key: string
    status: LoadStatus
    response: PlayerComparisonResponse | null
    error: unknown
  }>({ key: '', status: 'loading', response: null, error: null })
  const [retryToken, setRetryToken] = useState(0)
  const [directoryRetryToken, setDirectoryRetryToken] = useState(0)

  // The contextual player (from Player Profile → Compare) is applied to Player A
  // at most once per distinct id. This prevents a user's own selection from being
  // overwritten if the parent re-renders with the same contextual parameter, while
  // still applying a different id when navigating from another profile.
  const appliedContextPlayerRef = useRef<string | null>(null)

  const selectedIds = useMemo(
    () => selectedOptions.map((option) => option.player_id),
    [selectedOptions],
  )
  const selectedIdsKey = selectedIds.join('|')

  const contextLoading = contextPlayerId !== null && contextPlayer?.key !== contextPlayerId
  const contextSettled = contextPlayer !== null && contextPlayer.key === contextPlayerId
  const contextResolvedOption = contextSettled ? contextPlayer.option : null

  // Resolve the contextual player id to a canonical option via the existing
  // player detail endpoint. Invalid ids (404) and lookup failures are surfaced
  // without blocking the normal comparison workflow. The resolved player is
  // placed as Player A before the default priming below runs, so the default
  // Player B is never the contextual player itself.
  useEffect(() => {
    if (contextPlayerId === null) return undefined
    let cancelled = false
    resolveContextPlayer(contextPlayerId)
      .then((option) => {
        if (cancelled) return
        setContextPlayer({
          key: contextPlayerId,
          status: option ? 'resolved' : 'invalid',
          option,
        })
        if (option && appliedContextPlayerRef.current !== option.player_id) {
          appliedContextPlayerRef.current = option.player_id
          setSelectedOptions((current) => {
            const rest = current.filter(
              (candidate) => candidate.player_id !== option.player_id,
            )
            return [option, ...rest].slice(0, MAX_PLAYERS)
          })
        }
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setContextPlayer({ key: contextPlayerId, status: 'error', option: null, error })
      })
    return () => {
      cancelled = true
    }
  }, [contextPlayerId, contextRetryToken])

  // Initial load only primes the selection: it fills the remaining slots with
  // the first directory entries (a default Player B distinct from Player A).
  // All further searching/selection happens server-side inside the PlayerPicker.
  useEffect(() => {
    if (contextLoading) return undefined
    let cancelled = false
    const contextId = contextResolvedOption?.player_id ?? null
    getPlayerDirectory({ limit: MIN_PLAYERS, offset: 0 })
      .then((response) => {
        if (cancelled) return
        const defaults = response.items
          .map(toComparisonPlayerOption)
          .filter((option) => option.player_id !== contextId)
        setSelectedOptions((current) => {
          if (current.length >= MIN_PLAYERS) return current
          const existingIds = new Set(current.map((option) => option.player_id))
          const next = [...current]
          for (const option of defaults) {
            if (next.length >= MIN_PLAYERS) break
            if (existingIds.has(option.player_id)) continue
            existingIds.add(option.player_id)
            next.push(option)
          }
          return next.slice(0, MAX_PLAYERS)
        })
        setDirectoryError(null)
        setDirectoryStatus('success')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setDirectoryError(error)
        setDirectoryStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [directoryRetryToken, contextLoading, contextResolvedOption])

  const comparisonRequestKey = `${selectedIdsKey}:${format}:${retryToken}`

  // The response is keyed to the exact selection and format so a stale result
  // is never rendered during a pending request.
  useEffect(() => {
    if (selectedIds.length < MIN_PLAYERS || selectedIds.length > MAX_PLAYERS) {
      return
    }
    let cancelled = false
    const requestedIds = [...selectedIds]
    getPlayerComparison({ playerIds: requestedIds, format })
      .then((response) => {
        if (cancelled) return
        setComparisonState({
          key: comparisonRequestKey,
          status: 'success',
          response,
          error: null,
        })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setComparisonState({
          key: comparisonRequestKey,
          status: 'error',
          response: null,
          error,
        })
      })
    return () => {
      cancelled = true
    }
  }, [comparisonRequestKey, format, retryToken, selectedIds])

  const optionById = useMemo(
    () => new Map(selectedOptions.map((option) => [option.player_id, option])),
    [selectedOptions],
  )

  const selectPlayer = useCallback((index: number, player: ComparisonPlayerOption) => {
    setSelectedOptions((current) => {
      if (current.some((option) => option.player_id === player.player_id)) return current
      const next = [...current]
      if (index < next.length) next[index] = player
      else if (next.length < MAX_PLAYERS) next.push(player)
      return next
    })
  }, [])

  const addPlayer = useCallback((player: ComparisonPlayerOption) => {
    setSelectedOptions((current) => {
      if (
        current.some((option) => option.player_id === player.player_id) ||
        current.length >= MAX_PLAYERS
      ) {
        return current
      }
      return [...current, player]
    })
  }, [])

  const removePlayer = useCallback((playerId: string) => {
    setSelectedOptions((current) => current.filter((option) => option.player_id !== playerId))
  }, [])

  function swapPlayers() {
    if (selectedOptions.length < MIN_PLAYERS) return
    setSelectedOptions((current) => [
      current[1],
      current[0],
      ...current.slice(2),
    ])
  }

  function retryDirectory() {
    setDirectoryStatus('loading')
    setDirectoryError(null)
    setDirectoryRetryToken((token) => token + 1)
  }

  function retryComparison() {
    setRetryToken((token) => token + 1)
  }

  const comparisonStatus =
    comparisonState.key === comparisonRequestKey ? comparisonState.status : 'loading'
  const comparisonError =
    comparisonState.key === comparisonRequestKey ? comparisonState.error : null
  const comparison =
    comparisonState.key === comparisonRequestKey ? comparisonState.response : null
  const displayedPlayers = comparison?.players ?? []
  const visibleColorMap = buildPlayerColorMap(displayedPlayers.map((player) => player.player_id))

  const initializationPending = contextLoading || directoryStatus === 'loading'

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
        {contextPlayerId !== null &&
          contextPlayer !== null &&
          contextPlayer.key === contextPlayerId &&
          contextPlayer.status !== 'resolved' && (
            <div
              role="alert"
              className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-control border border-amber-200 bg-amber-50 px-3 py-2 text-caption text-amber-800"
            >
              <span>
                {contextPlayer.status === 'invalid'
                  ? `Player "${contextPlayerId}" could not be found. Select players manually below.`
                  : `Could not load player "${contextPlayerId}". Select players manually below.`}
              </span>
              {contextPlayer.status === 'error' && (
                <button
                  type="button"
                  onClick={() => setContextRetryToken((token) => token + 1)}
                  className="rounded-control border border-amber-300 px-2 py-1 text-micro font-medium text-amber-900 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                >
                  Retry player lookup
                </button>
              )}
            </div>
          )}
        {initializationPending ? (
          <div role="status" className="flex min-h-24 flex-col items-center justify-center gap-2 text-center">
            <p className="text-caption font-medium text-ink">Loading player directory...</p>
            <p className="text-micro text-muted">Fetching canonical players from the backend.</p>
          </div>
        ) : directoryStatus === 'error' ? (
          <div role="alert" className="flex flex-col items-center gap-3 text-center">
            <p className="text-caption font-semibold text-ink">Could not load eligible players</p>
            <p className="text-caption text-muted">{getErrorMessage(directoryError)}</p>
            <button
              type="button"
              onClick={retryDirectory}
              className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            >
              Retry
            </button>
          </div>
        ) : (
          <>
            <div className="flex items-end gap-4 max-sm:flex-col max-sm:items-stretch">
              <PlayerPicker
                label="Player A"
                player={selectedOptions[0] ?? null}
                excludedPlayerIds={selectedIds.filter((id) => id !== selectedOptions[0]?.player_id)}
                onSelect={(player) => selectPlayer(0, player)}
              />
              <button
                type="button"
                onClick={swapPlayers}
                aria-label="Swap selected players"
                title="Swap players"
                disabled={selectedOptions.length < MIN_PLAYERS}
                className="control mb-px flex size-9 shrink-0 items-center justify-center text-muted hover:bg-subtle hover:text-ink disabled:cursor-not-allowed disabled:opacity-50 max-sm:self-center"
              >
                <ArrowLeftRight aria-hidden="true" size={15} />
              </button>
              <PlayerPicker
                label="Player B"
                player={selectedOptions[1] ?? null}
                excludedPlayerIds={selectedIds.filter((id) => id !== selectedOptions[1]?.player_id)}
                onSelect={(player) => selectPlayer(1, player)}
              />
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border-subtle pt-4">
              <span className="text-micro font-medium text-muted">Selected players ({selectedOptions.length}/{MAX_PLAYERS})</span>
              {selectedOptions.slice(2).map((option) => (
                <span key={option.player_id} className="inline-flex items-center gap-1 rounded-full bg-sand px-2 py-1 text-micro text-ink">
                  {option.displayName}
                  <button
                    type="button"
                    onClick={() => removePlayer(option.player_id)}
                    aria-label={`Remove ${option.displayName}`}
                    className="rounded px-1 text-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                  >
                    ×
                  </button>
                </span>
              ))}
              {selectedOptions.length < MAX_PLAYERS && (
                <div className="w-48 min-w-0">
                  <PlayerPicker
                    label="Add player"
                    player={null}
                    excludedPlayerIds={selectedIds}
                    onSelect={addPlayer}
                  />
                </div>
              )}
              {selectedOptions.length >= MAX_PLAYERS && (
                <span className="text-micro text-muted">Maximum of five players reached.</span>
              )}
            </div>

            <PlayerRecommendations
              selectedPlayerIds={selectedIds}
              maxPlayers={MAX_PLAYERS}
              onAddPlayer={addPlayer}
            />
          </>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4">
          <div className="inline-flex rounded-control bg-sand p-1" aria-label="Comparison format">
            {formats.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={format === item.value}
                onClick={() => setFormat(item.value)}
                style={{ color: format === item.value ? 'var(--text-inverse)' : 'var(--text-primary)' }}
                className={`rounded px-2.5 py-1 text-micro transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${format === item.value ? 'bg-forest text-white shadow-sm' : 'text-ink hover:bg-white/60'
                  }`}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="inline-flex rounded-control bg-sand p-1" aria-label="Metric type">
            {(['Batting Metrics', 'Bowling Metrics', 'Fielding Metrics'] as const).map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={metricView === item}
                onClick={() => setMetricView(item)}
                style={{ color: metricView === item ? 'var(--text-inverse)' : 'var(--text-primary)' }}
                className={`rounded px-2.5 py-1 text-micro transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${metricView === item ? 'bg-forest text-white shadow-sm' : 'text-ink hover:bg-white/60'
                  }`}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
      </section>

      {directoryStatus === 'success' && selectedOptions.length >= MIN_PLAYERS && comparisonStatus === 'loading' && (
        <div role="status" aria-live="polite" className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {[1, 2].map((item) => (
            <div key={item} className="surface-card h-20 animate-pulse p-4">
              <div className="h-4 w-32 rounded bg-subtle" />
              <div className="mt-2 h-3 w-48 rounded bg-subtle" />
            </div>
          ))}
          <p className="sr-only">Loading comparison...</p>
        </div>
      )}

      {directoryStatus === 'success' && selectedOptions.length >= MIN_PLAYERS && comparisonStatus === 'error' && (
        <section role="alert" className="surface-card flex flex-col items-center gap-3 p-8 text-center">
          <p className="text-caption font-semibold text-ink">Could not load comparison</p>
          <p className="max-w-xl text-caption text-muted">{getErrorMessage(comparisonError)}</p>
          <button
            type="button"
            onClick={retryComparison}
            className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Retry
          </button>
        </section>
      )}

      {directoryStatus === 'success' && selectedOptions.length >= MIN_PLAYERS && comparisonStatus === 'success' && comparison && (
        <>
          {displayedPlayers.length === 0 ? (
            <section className="surface-card p-8 text-center text-caption text-muted">
              No comparison data is available for the selected players and format.
            </section>
          ) : (
            <>
              <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2">
                {displayedPlayers.map((player) => (
                  <PlayerCard
                    key={player.player_id}
                    player={player}
                    option={optionById.get(player.player_id)}
                    color={visibleColorMap.get(player.player_id) ?? '#78897b'}
                  />
                ))}
              </div>
              <HeadToHeadTable players={displayedPlayers} metricView={metricView} />
              <ComparisonCharts
                players={displayedPlayers}
                format={format}
                metricView={metricView}
              />
            </>
          )}
        </>
      )}

      <section className="flex flex-wrap items-center justify-between gap-4 rounded-panel bg-forest px-5 py-4 text-white">
        <div className="min-w-0">
          <h2 className="font-heading text-body font-medium">Predictive modelling</h2>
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
