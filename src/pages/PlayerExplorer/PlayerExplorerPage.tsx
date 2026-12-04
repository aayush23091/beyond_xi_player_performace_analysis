import { useMemo, useState } from 'react'
import PlayerFilters, {
  type PlayerFormat,
  type PlayerSort,
} from './components/PlayerFilters'
import PlayerResults, {
  type DisplayMode,
  type StatView,
} from './components/PlayerResults'
import { playerCountries, playerRoles, players, type Player } from './playerData'

interface PlayerExplorerPageProps {
  onViewProfile: (player: Player) => void
}

function PlayerExplorerPage({ onViewProfile }: PlayerExplorerPageProps) {
  const [search, setSearch] = useState('')
  const [format, setFormat] = useState<PlayerFormat>('All Formats')
  const [country, setCountry] = useState('All Countries')
  const [role, setRole] = useState('All Roles')
  const [sort, setSort] = useState<PlayerSort>('Player Name')
  const [sortChanged, setSortChanged] = useState(false)
  const [statView, setStatView] = useState<StatView>('Batting')
  const [displayMode, setDisplayMode] = useState<DisplayMode>('List')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  const filteredPlayers = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    const matchingPlayers = players.filter((player) => {
      const matchesSearch =
        query.length === 0 ||
        player.name.toLocaleLowerCase().includes(query) ||
        player.country.toLocaleLowerCase().includes(query) ||
        player.role.toLocaleLowerCase().includes(query)
      const matchesFormat = format === 'All Formats' || player.formats.includes(format)
      const matchesCountry = country === 'All Countries' || player.country === country
      const matchesRole = role === 'All Roles' || player.role === role
      return matchesSearch && matchesFormat && matchesCountry && matchesRole
    })

    if (sort === 'Player Name' && !sortChanged) {
      return matchingPlayers
    }

    return [...matchingPlayers].sort((first, second) => {
      if (sort === 'Player Name') {
        return first.name.localeCompare(second.name)
      }

      const firstValue =
        sort === 'Matches'
          ? first.matches
          : sort === 'Runs'
            ? first.runs
            : sort === 'Batting Average'
              ? first.battingAverage
              : first.bowlingAverage
      const secondValue =
        sort === 'Matches'
          ? second.matches
          : sort === 'Runs'
            ? second.runs
            : sort === 'Batting Average'
              ? second.battingAverage
              : second.bowlingAverage
      if (firstValue === null) return 1
      if (secondValue === null) return -1
      return secondValue - firstValue
    })
  }, [country, format, role, search, sort, sortChanged])

  const pageCount = Math.max(1, Math.ceil(filteredPlayers.length / pageSize))
  const currentPage = Math.min(page, pageCount)
  const visiblePlayers = filteredPlayers.slice(
    (currentPage - 1) * pageSize,
    currentPage * pageSize,
  )

  function clearFilters() {
    setSearch('')
    setFormat('All Formats')
    setCountry('All Countries')
    setRole('All Roles')
    setSort('Player Name')
    setSortChanged(false)
    setPage(1)
  }

  function updatePageSize(size: number) {
    setPageSize(size)
    setPage(1)
  }

  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <div>
        <h2 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
          Explore players.
        </h2>
        <p className="mt-1 text-caption text-olive-slate">
          Discover international cricketers and analyse their performance across formats.
        </p>
      </div>

      <PlayerFilters
        search={search}
        format={format}
        country={country}
        role={role}
        sort={sort}
        countries={playerCountries}
        roles={playerRoles}
        onSearchChange={(value) => {
          setSearch(value)
          setPage(1)
        }}
        onFormatChange={(value) => {
          setFormat(value)
          setPage(1)
        }}
        onCountryChange={(value) => {
          setCountry(value)
          setPage(1)
        }}
        onRoleChange={(value) => {
          setRole(value)
          setPage(1)
        }}
        onSortChange={(value) => {
          setSort(value)
          setSortChanged(true)
          setPage(1)
        }}
        onClear={clearFilters}
      />

      <PlayerResults
        players={visiblePlayers}
        totalPlayers={filteredPlayers.length}
        page={currentPage}
        pageSize={pageSize}
        pageCount={pageCount}
        statView={statView}
        displayMode={displayMode}
        onStatViewChange={setStatView}
        onDisplayModeChange={setDisplayMode}
        onPageChange={setPage}
        onPageSizeChange={updatePageSize}
        onViewProfile={onViewProfile}
      />
    </div>
  )
}

export default PlayerExplorerPage
