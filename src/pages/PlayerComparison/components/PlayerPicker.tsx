import { Check, ChevronDown, LoaderCircle, Search } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { getPlayerDirectory } from '../../../services/players'
import { toDirectoryPlayer } from '../../PlayerExplorer/playerIdentity'

export interface ComparisonPlayerOption {
  player_id: string
  displayName: string
  source_names: string[]
}

interface PlayerPickerProps {
  label: string
  player: ComparisonPlayerOption | null
  excludedPlayerIds: string[]
  disabled?: boolean
  onSelect: (player: ComparisonPlayerOption) => void
}

type SearchStatus = 'idle' | 'loading' | 'success' | 'error'

/** Backend allows limit 1–100; 20 keeps each search request lightweight while remaining easy to extend with "Load more". */
const SEARCH_PAGE_SIZE = 20
/** Debounce window (ms) so rapid typing does not fire a request per keystroke. */
export const PICKER_SEARCH_DEBOUNCE_MS = 300

function toOption(item: { player_id: string; source_names: string[] }): ComparisonPlayerOption {
  const directoryPlayer = toDirectoryPlayer(item)
  return {
    player_id: directoryPlayer.player_id,
    displayName: directoryPlayer.displayName,
    source_names: directoryPlayer.source_names,
  }
}

function PlayerPicker({
  label,
  player,
  excludedPlayerIds,
  disabled = false,
  onSelect,
}: PlayerPickerProps) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<ComparisonPlayerOption[]>([])
  const [status, setStatus] = useState<SearchStatus>('idle')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [totalItems, setTotalItems] = useState(0)
  const [nextOffset, setNextOffset] = useState<number | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [reloadToken, setReloadToken] = useState(0)

  // Request sequence guard: every new search increments the token so a slow,
  // stale response can never overwrite a newer query's results.
  const requestSequence = useRef(0)
  const activeQuery = useRef('')

  const runSearch = useCallback(async (query: string, offset: number) => {
    const sequence = ++requestSequence.current
    activeQuery.current = query
    if (offset === 0) {
      setStatus('loading')
      setErrorMessage(null)
    } else {
      setLoadingMore(true)
    }
    try {
      const response = await getPlayerDirectory({
        q: query.trim() || undefined,
        limit: SEARCH_PAGE_SIZE,
        offset,
      })
      if (sequence !== requestSequence.current) return
      const mapped = response.items.map(toOption)
      setResults((current) => (offset === 0 ? mapped : [...current, ...mapped]))
      setTotalItems(response.total_items)
      setNextOffset(
        response.offset + response.items.length < response.total_items
          ? response.offset + response.items.length
          : null,
      )
      setStatus('success')
    } catch (error: unknown) {
      if (sequence !== requestSequence.current) return
      if (offset === 0) {
        setResults([])
        setStatus('error')
        setErrorMessage(
          error instanceof Error && error.message
            ? error.message
            : 'Could not search the player directory.',
        )
      } else {
        // Keep existing results; surface the failure as an inline error state.
        setStatus('error')
        setErrorMessage(
          error instanceof Error && error.message
            ? error.message
            : 'Could not load more players.',
        )
      }
    } finally {
      if (sequence === requestSequence.current) {
        setLoadingMore(false)
      }
    }
  }, [])

  // Debounced server-side search whenever the dropdown is open (or the query changes while open).
  useEffect(() => {
    if (!open || disabled) return undefined
    const timer = window.setTimeout(() => {
      void runSearch(search, 0)
    }, PICKER_SEARCH_DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
    }
  }, [open, disabled, search, reloadToken, runSearch])

  function closeDropdown() {
    // Invalidate any in-flight response so a late result cannot update a closed list.
    requestSequence.current += 1
    setOpen(false)
    setSearch('')
    setResults([])
    setTotalItems(0)
    setNextOffset(null)
    setStatus('idle')
    setErrorMessage(null)
  }

  function toggleDropdown() {
    if (open) {
      closeDropdown()
    } else {
      setOpen(true)
    }
  }

  function choose(candidate: ComparisonPlayerOption) {
    onSelect(candidate)
    closeDropdown()
  }

  function loadMore() {
    if (nextOffset === null || loadingMore) return
    void runSearch(activeQuery.current, nextOffset)
  }

  function retry() {
    setReloadToken((token) => token + 1)
  }

  const visibleResults = results.filter(
    (candidate) => !excludedPlayerIds.includes(candidate.player_id),
  )
  const hasMore = nextOffset !== null && visibleResults.length > 0

  return (
    <div className="relative min-w-0 flex-1">
      <label className="mb-1 flex items-center gap-1 text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
        <span className="size-1.5 rounded-full bg-sage" />
        {label}
      </label>
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={`${label}: ${player?.displayName ?? 'Select player'}`}
        disabled={disabled}
        onClick={toggleDropdown}
        className="control flex h-10 w-full items-center justify-between gap-3 px-3 text-left text-caption hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-60"
      >
        <span className="truncate font-medium text-ink">
          {player ? player.displayName : 'Select player'}
        </span>
        <ChevronDown aria-hidden="true" size={14} className="shrink-0 text-muted" />
      </button>

      {open && !disabled && (
        <div className="absolute left-0 right-0 top-full z-30 mt-1 rounded-card border border-border-default bg-white p-2 shadow-popover">
          <label className="flex h-9 items-center gap-2 rounded-control border border-border-default px-2 text-muted focus-within:ring-2 focus-within:ring-sage">
            <Search aria-hidden="true" size={14} />
            <input
              autoFocus
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search all players"
              aria-label={`Search ${label.toLocaleLowerCase()} players`}
              className="min-w-0 flex-1 bg-transparent text-caption text-ink outline-none placeholder:text-muted"
            />
            {status === 'loading' && (
              <LoaderCircle
                aria-hidden="true"
                size={14}
                className="shrink-0 animate-spin text-muted"
              />
            )}
          </label>

          <ul
            role="listbox"
            aria-label={`${label} players`}
            aria-busy={status === 'loading'}
            className="mt-1 max-h-52 overflow-y-auto"
          >
            {status === 'loading' ? (
              <li role="status" className="px-2 py-3 text-caption text-muted">
                Searching players...
              </li>
            ) : status === 'error' && visibleResults.length === 0 ? (
              <li role="alert" className="flex flex-col gap-2 px-2 py-3 text-caption text-muted">
                <span>Could not search players. {errorMessage}</span>
                <button
                  type="button"
                  onClick={retry}
                  className="self-start rounded-control border border-border-default px-2 py-1 text-micro font-medium text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                >
                  Retry search
                </button>
              </li>
            ) : visibleResults.length > 0 ? (
              <>
                {visibleResults.map((candidate) => (
                  <li key={candidate.player_id}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={candidate.player_id === player?.player_id}
                      onClick={() => choose(candidate)}
                      className="flex w-full items-center justify-between rounded-control px-2 py-2 text-left text-caption hover:bg-subtle"
                    >
                      <span className="min-w-0">
                        <span className="block truncate font-medium text-ink">
                          {candidate.displayName}
                        </span>
                        <span className="text-micro text-muted">{candidate.player_id}</span>
                      </span>
                      {candidate.player_id === player?.player_id && (
                        <Check aria-hidden="true" size={14} className="shrink-0 text-sage" />
                      )}
                    </button>
                  </li>
                ))}
                {hasMore && (
                  <li className="px-2 pt-1">
                    <button
                      type="button"
                      onClick={loadMore}
                      disabled={loadingMore}
                      className="w-full rounded-control border border-border-default px-2 py-1.5 text-micro font-medium text-ink hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                    >
                      {loadingMore
                        ? 'Loading more...'
                        : `Load more players (${visibleResults.length} of ${totalItems})`}
                    </button>
                  </li>
                )}
                {status === 'error' && errorMessage && (
                  <li role="alert" className="px-2 py-2 text-micro text-muted">
                    Could not load more players. {errorMessage}
                  </li>
                )}
              </>
            ) : (
              <li className="px-2 py-3 text-caption text-muted">
                {search.trim()
                  ? `No players match "${search.trim()}".`
                  : 'No players available to select.'}
              </li>
            )}
          </ul>
        </div>
      )}
    </div>
  )
}

export default PlayerPicker
