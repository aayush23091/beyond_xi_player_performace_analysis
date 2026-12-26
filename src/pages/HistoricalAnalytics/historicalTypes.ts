import type { AnalyticsFormat } from '../../types/api'

export type HistoricalFormat = AnalyticsFormat

export interface HistoricalFormatOption {
  value: HistoricalFormat
  label: string
}

export const historicalFormats: HistoricalFormatOption[] = [
  { value: 'all', label: 'All Formats' },
  { value: 'test', label: 'Test' },
  { value: 'odi', label: 'ODI' },
  { value: 't20i', label: 'T20I' },
]

export function formatHistoricalLabel(format: HistoricalFormat): string {
  switch (format) {
    case 'test':
      return 'Test'
    case 'odi':
      return 'ODI'
    case 't20i':
      return 'T20I'
    default:
      return 'All Formats'
  }
}
