import { Filter, Search } from 'lucide-react'
import type { PlayerCategory, PlayerFormat } from '../../../types/api'

export type ExplorerFormat = PlayerFormat

interface PlayerFiltersProps {
  search: string
  category: PlayerCategory
  format: ExplorerFormat
  onSearchChange: (value: string) => void
  onCategoryChange: (value: PlayerCategory) => void
  onFormatChange: (value: ExplorerFormat) => void
  onClear: () => void
}

const labelClassName =
  'mb-2 block text-micro font-medium uppercase tracking-[0.08em] text-olive-slate'

const categories: { value: PlayerCategory; label: string }[] = [
  { value: 'batting', label: 'Batting' },
  { value: 'bowling', label: 'Bowling' },
]

const formats: { value: ExplorerFormat; label: string }[] = [
  { value: 'all', label: 'All formats' },
  { value: 'test', label: 'Test' },
  { value: 'odi', label: 'ODI' },
  { value: 't20i', label: 'T20I' },
]

function PlayerFilters({
  search,
  category,
  format,
  onSearchChange,
  onCategoryChange,
  onFormatChange,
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

      <div className="mt-5 grid grid-cols-1 gap-4 border-t border-border-subtle pt-5 sm:grid-cols-2">
        <div>
          <p className={labelClassName}>Ranking category</p>
          <div
            role="group"
            aria-label="Ranking category"
            className="inline-flex items-center rounded-control border border-border-default bg-sand p-1"
          >
            {categories.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={category === item.value}
                onClick={() => onCategoryChange(item.value)}
                style={{
                  color:
                    category === item.value
                      ? 'var(--text-inverse)'
                      : 'var(--text-primary)',
                }}
                className={`h-8 rounded px-3 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${category === item.value
                    ? 'bg-forest text-white'
                    : 'text-muted hover:bg-white/70'
                  }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
        <div>
          <p className={labelClassName}>Format</p>
          <div
            role="group"
            aria-label="Format"
            className="inline-flex flex-wrap items-center rounded-control border border-border-default bg-sand p-1"
          >
            {formats.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={format === item.value}
                onClick={() => onFormatChange(item.value)}
                style={{
                  color:
                    format === item.value
                      ? 'var(--text-inverse)'
                      : 'var(--text-primary)',
                }}
                className={`h-8 rounded px-3 text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${format === item.value
                    ? 'bg-forest text-white'
                    : 'text-muted hover:bg-white/70'
                  }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <p className="mt-3 text-micro text-olive-slate">
        {category === 'batting'
          ? 'Ranked by total runs'
          : 'Ranked by wickets taken'}{' '}
        from stored Cricsheet statistics
        {format === 'all' ? ' across all formats (career totals)' : ` in ${formatLabel(format)}`}.
        Super-over records are excluded.
      </p>
    </section>
  )
}

function formatLabel(format: ExplorerFormat): string {
  switch (format) {
    case 'test':
      return 'Test'
    case 'odi':
      return 'ODI'
    case 't20i':
      return 'T20I'
    default:
      return 'all formats'
  }
}

export default PlayerFilters
