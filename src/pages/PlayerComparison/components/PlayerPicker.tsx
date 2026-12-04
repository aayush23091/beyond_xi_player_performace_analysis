import { Check, ChevronDown, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { Player } from '../../PlayerExplorer/playerData'

interface PlayerPickerProps {
  label: string
  player: Player
  players: Player[]
  excludedPlayerId: string
  onSelect: (player: Player) => void
}

function PlayerPicker({
  label,
  player,
  players,
  excludedPlayerId,
  onSelect,
}: PlayerPickerProps) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const matchingPlayers = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    return players.filter(
      (candidate) =>
        candidate.id !== excludedPlayerId &&
        (query.length === 0 ||
          candidate.name.toLocaleLowerCase().includes(query) ||
          candidate.country.toLocaleLowerCase().includes(query) ||
          candidate.role.toLocaleLowerCase().includes(query)),
    )
  }, [excludedPlayerId, players, search])

  function choose(candidate: Player) {
    onSelect(candidate)
    setOpen(false)
    setSearch('')
  }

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
        aria-label={`${label}: ${player.name}`}
        onClick={() => setOpen((isOpen) => !isOpen)}
        className="control flex h-10 w-full items-center justify-between gap-3 px-3 text-left text-caption hover:bg-subtle"
      >
        <span className="truncate font-medium text-ink">
          {player.name} — {player.country} · {player.role}
        </span>
        <ChevronDown aria-hidden="true" size={14} className="shrink-0 text-muted" />
      </button>
      {open && (
        <div className="absolute left-0 right-0 top-full z-30 mt-1 rounded-card border border-border-default bg-white p-2 shadow-popover">
          <label className="flex h-9 items-center gap-2 rounded-control border border-border-default px-2 text-muted focus-within:ring-2 focus-within:ring-sage">
            <Search aria-hidden="true" size={14} />
            <input
              autoFocus
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search players"
              aria-label={`Search ${label.toLocaleLowerCase()} players`}
              className="min-w-0 flex-1 bg-transparent text-caption text-ink outline-none placeholder:text-muted"
            />
          </label>
          <ul role="listbox" aria-label={`${label} players`} className="mt-1 max-h-52 overflow-y-auto">
            {matchingPlayers.length > 0 ? (
              matchingPlayers.map((candidate) => (
                <li key={candidate.id}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={candidate.id === player.id}
                    onClick={() => choose(candidate)}
                    className="flex w-full items-center justify-between rounded-control px-2 py-2 text-left text-caption hover:bg-subtle"
                  >
                    <span>
                      <span className="block font-medium text-ink">{candidate.name}</span>
                      <span className="text-micro text-muted">
                        {candidate.country} · {candidate.role}
                      </span>
                    </span>
                    {candidate.id === player.id && (
                      <Check aria-hidden="true" size={14} className="text-sage" />
                    )}
                  </button>
                </li>
              ))
            ) : (
              <li className="px-2 py-3 text-caption text-muted">No matching players.</li>
            )}
          </ul>
        </div>
      )}
    </div>
  )
}

export default PlayerPicker
