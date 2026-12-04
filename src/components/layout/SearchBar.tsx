import { Search } from 'lucide-react'

interface SearchBarProps {
  value: string
  onChange: (value: string) => void
}

function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <label className="control flex h-9 min-w-36 items-center gap-2 px-3 text-caption text-muted focus-within:border-sage sm:w-52">
      <Search aria-hidden="true" size={15} strokeWidth={1.8} className="shrink-0" />
      <span className="sr-only">Search players</span>
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Search players..."
        className="min-w-0 flex-1 bg-transparent text-ink outline-none placeholder:text-muted/80"
      />
    </label>
  )
}

export default SearchBar
