import { useEffect, useRef, useState } from 'react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { getPlayerDirectory } from '../../services/players'
import type {
  PlayerCategory,
  PlayerDirectoryResponse,
  PlayerFormat,
} from '../../types/api'
import PlayerFilters from './components/PlayerFilters'
import PlayerResults, {
  type DisplayMode,
} from './components/PlayerResults'
import { toDirectoryPlayer, type DirectoryPlayer } from './playerIdentity'

interface PlayerExplorerPageProps {
  onViewProfile: (player: DirectoryPlayer) => void
}

type LoadStatus = 'loading' | 'success' | 'error'

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 503) {
      return 'Player data is temporarily unavailable. Please try again.'
    }
    if (error.status === 404) {
      return 'The player directory could not be found.'
    }
    if (error.status === 422) {
      return 'The player directory request was rejected.'
    }
    return `Could not load players (HTTP ${error.status}).`
  }

  if (error instanceof NetworkError) {
    return 'Network error. Check your connection and try again.'
  }

  if (error instanceof TimeoutError) {
    return 'The request timed out. Please try again.'
  }

  return 'Could not load players. Please try again.'
}

function PlayerExplorerPage({ onViewProfile }: PlayerExplorerPageProps) {
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState<PlayerCategory>('batting')
  const [format, setFormat] = useState<PlayerFormat>('all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [retryToken, setRetryToken] = useState(0)
  const [response, setResponse] = useState<PlayerDirectoryResponse | null>(null)
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [error, setError] = useState<unknown>(null)
  const [displayMode, setDisplayMode] = useState<DisplayMode>('List')
  const requestSequence = useRef(0)

  useEffect(() => {
    const sequence = ++requestSequence.current
    let cancelled = false

    getPlayerDirectory({
      q: search.trim() || undefined,
      category,
      format,
      sort_order: 'desc',
      limit: pageSize,
      offset: (page - 1) * pageSize,
    })
      .then((nextResponse) => {
        // Drop the response if the component unmounted or a newer request
        // was issued after this one started (stale-response protection).
        if (cancelled || sequence !== requestSequence.current) {
          return
        }
        setResponse(nextResponse)
        setStatus('success')
      })
      .catch((nextError: unknown) => {
        if (cancelled || sequence !== requestSequence.current) {
          return
        }
        setError(nextError)
        setStatus('error')
      })

    return () => {
      cancelled = true
    }
  }, [search, category, format, page, pageSize, retryToken])

  const players = response?.items ?? []
  const totalPlayers = response?.total_items ?? 0
  const pageCount = Math.max(1, Math.ceil(totalPlayers / pageSize))
  const currentPage = Math.min(page, pageCount)
  const directoryPlayers = players.map(toDirectoryPlayer)
  const errorMessage = error ? getErrorMessage(error) : ''

  function beginRequest() {
    setStatus('loading')
    setError(null)
  }

  function updateSearch(value: string) {
    setSearch(value)
    setPage(1)
    beginRequest()
  }

  function updateCategory(value: PlayerCategory) {
    if (value === category) {
      return
    }
    setCategory(value)
    setPage(1)
    beginRequest()
  }

  function updateFormat(value: PlayerFormat) {
    if (value === format) {
      return
    }
    setFormat(value)
    setPage(1)
    beginRequest()
  }

  function changePage(nextPage: number) {
    setPage(nextPage)
    beginRequest()
  }

  function clearSearch() {
    updateSearch('')
  }

  function updatePageSize(size: number) {
    setPageSize(size)
    setPage(1)
    beginRequest()
  }

  function retry() {
    setRetryToken((token) => token + 1)
    beginRequest()
  }

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <div>
        <h2 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
          Explore players.
        </h2>
        <p className="mt-1 text-caption text-olive-slate">
          Discover international cricketers and analyse their performance across
          formats.
        </p>
      </div>

      <PlayerFilters
        search={search}
        category={category}
        format={format}
        onSearchChange={updateSearch}
        onCategoryChange={updateCategory}
        onFormatChange={updateFormat}
        onClear={clearSearch}
      />

      <PlayerResults
        players={directoryPlayers}
        totalPlayers={totalPlayers}
        page={currentPage}
        pageSize={pageSize}
        pageCount={pageCount}
        status={status}
        errorMessage={errorMessage}
        search={search}
        category={category}
        displayMode={displayMode}
        onDisplayModeChange={setDisplayMode}
        onPageChange={changePage}
        onPageSizeChange={updatePageSize}
        onRetry={retry}
        onViewProfile={onViewProfile}
      />
    </div>
  )
}

export default PlayerExplorerPage
