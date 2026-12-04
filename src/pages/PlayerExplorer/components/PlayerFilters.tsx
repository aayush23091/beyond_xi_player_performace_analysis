import { Filter, Search } from 'lucide-react'
import type { PlayerRole } from '../playerData'

export type PlayerFormat = 'All Formats' | 'Test' | 'ODI' | 'T20I'
export type PlayerSort =
  | 'Player Name'
  | 'Matches'
  | 'Runs'
  | 'Batting Average'
  | 'Bowling Average'

interface PlayerFiltersProps {
  search: string
  format: PlayerFormat
  country: string
  role: string
  sort: PlayerSort
  countries: string[]
  roles: PlayerRole[]
  onSearchChange: (value: string) => void
  onFormatChange: (value: PlayerFormat) => void
  onCountryChange: (value: string) => void
  onRoleChange: (value: string) => void
  onSortChange: (value: PlayerSort) => void
  onClear: () => void
}

const fieldClassName =
  'control h-10 w-full appearance-auto px-3 text-caption text-ink focus-visible:border-sage'
const labelClassName = 'mb-2 block text-micro font-medium uppercase tracking-[0.08em] text-olive-slate'

function PlayerFilters({
  search,
  format,
  country,
  role,
  sort,
  countries,
  roles,
  onSearchChange,
  onFormatChange,
  onCountryChange,
  onRoleChange,
  onSortChange,
  onClear,
}: PlayerFiltersProps) {
  return (
    <section
      aria-label="Player filters"
      className="surface-card rounded-panel p-5 max-sm:p-4"
    >
      <div className="flex items-center gap-3 max-sm:items-stretch">
        <label className="control flex h-11 min-w-0 flex-1 items-center gap-3 rounded-control px-4 text-caption text-muted focus-within:border-sage">
          <Search aria-hidden="true" size={17} strokeWidth={1.8} className="shrink-0" />
          <span className="sr-only">Search international players</span>
          <input
            type="search"
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder="Search international players..."
            className="min-w-0 flex-1 bg-transparent text-body text-ink outline-none placeholder:text-muted/80"
          />
        </label>
        <button
          type="button"
          onClick={onClear}
          style={{ color: 'var(--text-tertiary)' }}
          className="control flex h-11 shrink-0 items-center gap-2 px-4 text-caption text-muted transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          <Filter aria-hidden="true" size={15} strokeWidth={1.8} />
          Clear filters
        </button>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-4 border-t border-border-subtle pt-5 sm:grid-cols-2 xl:grid-cols-4">
        <label>
          <span className={labelClassName}>Format</span>
          <select
            className={fieldClassName}
            value={format}
            onChange={(event) => onFormatChange(event.target.value as PlayerFormat)}
          >
            <option>All Formats</option>
            <option>Test</option>
            <option>ODI</option>
            <option>T20I</option>
          </select>
        </label>
        <label>
          <span className={labelClassName}>Country</span>
          <select
            className={fieldClassName}
            value={country}
            onChange={(event) => onCountryChange(event.target.value)}
          >
            <option value="All Countries">All Countries</option>
            {countries.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className={labelClassName}>Playing role</span>
          <select
            className={fieldClassName}
            value={role}
            onChange={(event) => onRoleChange(event.target.value)}
          >
            <option value="All Roles">All Roles</option>
            {roles.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className={labelClassName}>Sort by</span>
          <select
            className={fieldClassName}
            value={sort}
            onChange={(event) => onSortChange(event.target.value as PlayerSort)}
          >
            <option>Player Name</option>
            <option>Matches</option>
            <option>Runs</option>
            <option>Batting Average</option>
            <option>Bowling Average</option>
          </select>
        </label>
      </div>
    </section>
  )
}

export default PlayerFilters
