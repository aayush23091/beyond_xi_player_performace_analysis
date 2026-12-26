export type MatchFormat = 'All' | 'Test' | 'ODI' | 'T20I'
export type Discipline = 'Batting' | 'Bowling'

export const matchFormats: MatchFormat[] = ['All', 'Test', 'ODI', 'T20I']

const formatLabels: Record<MatchFormat, string> = {
  All: 'All Formats',
  Test: 'Test',
  ODI: 'ODI',
  T20I: 'T20I',
}

export function getFormatLabel(format: MatchFormat | string): string {
  if (format in formatLabels) {
    return formatLabels[format as MatchFormat]
  }
  return format.toUpperCase()
}

export function formatCompactNumber(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return '—'
  return new Intl.NumberFormat('en', {
    maximumFractionDigits: 2,
    notation: 'compact',
  }).format(value)
}

export function formatMetricNumber(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return '—'
  return new Intl.NumberFormat('en', {
    maximumFractionDigits: 1,
  }).format(value)
}
