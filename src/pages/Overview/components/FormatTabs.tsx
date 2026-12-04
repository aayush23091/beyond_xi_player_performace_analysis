import { matchFormats, type MatchFormat } from '../overviewData'

interface FormatTabsProps {
  value: MatchFormat
  onChange: (format: MatchFormat) => void
  label: string
}

function FormatTabs({ value, onChange, label }: FormatTabsProps) {
  return (
    <div role="group" aria-label={label} className="inline-flex h-7 shrink-0 items-center rounded border border-border-default bg-sand p-0.5">
      {matchFormats.map((format) => {
        const active = format === value
        return (
          <button
            key={format}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(format)}
            className={`h-full rounded px-2 text-[0.625rem] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
              active ? 'bg-forest text-white' : 'text-ink hover:bg-white/60'
            }`}
            style={{ color: active ? 'var(--text-inverse)' : undefined }}
          >
            {format}
          </button>
        )
      })}
    </div>
  )
}

export default FormatTabs
