export type CricketFormat = 'All Formats' | 'Test' | 'ODI' | 'T20I'

interface FormatSelectorProps {
  value: CricketFormat
  onChange: (format: CricketFormat) => void
}

function FormatSelector({ value, onChange }: FormatSelectorProps) {
  const formats: CricketFormat[] = ['All Formats', 'Test', 'ODI', 'T20I']

  return (
    <div
      role="group"
      aria-label="Select cricket format"
      className="flex h-9 items-center rounded-md border border-border-default bg-sand p-1"
    >
      {formats.map((format) => {
        const selected = format === value
        return (
          <button
            key={format}
            type="button"
            aria-pressed={selected}
            onClick={() => onChange(format)}
            style={{
              color: selected ? 'var(--text-inverse)' : 'var(--text-primary)',
            }}
            className={`h-full whitespace-nowrap rounded px-2.5 text-micro transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
              selected
                ? 'bg-forest text-white shadow-sm'
                : 'text-ink hover:bg-white/60'
            }`}
          >
            {format}
          </button>
        )
      })}
    </div>
  )
}

export default FormatSelector
