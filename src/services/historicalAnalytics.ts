import { get } from '../lib/apiClient'
import type {
  AnalyticsFormat,
  DismissalAnalyticsResponse,
  HistoricalTrendsResponse,
} from '../types/api'

export interface HistoricalAnalyticsQuery {
  format?: AnalyticsFormat
  start_year?: number | null
  end_year?: number | null
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || (typeof value === 'number' && Number.isFinite(value))
}

function isNullableInteger(value: unknown): value is number | null {
  return value === null || Number.isInteger(value)
}

function isNullableBoolean(value: unknown): value is boolean | null {
  return value === null || typeof value === 'boolean'
}

function isAnalyticsFormat(value: unknown): value is AnalyticsFormat {
  return (
    typeof value === 'string' &&
    (value === 'all' || value === 'test' || value === 'odi' || value === 't20i')
  )
}

function isHistoricalFilters(value: unknown): boolean {
  return (
    isRecord(value) &&
    isAnalyticsFormat(value.format) &&
    isNullableInteger(value.start_year) &&
    isNullableInteger(value.end_year)
  )
}

function isHistoricalCoverage(value: unknown): boolean {
  return (
    isRecord(value) &&
    isNullableInteger(value.coverage_start_year) &&
    isNullableInteger(value.coverage_end_year) &&
    isNullableInteger(value.first_year) &&
    isNullableInteger(value.last_year) &&
    typeof value.as_of === 'string' &&
    typeof value.coverage_end_partial === 'boolean' &&
    Array.isArray(value.partial_years) &&
    value.partial_years.every((year) => Number.isInteger(year))
  )
}

function isHistoricalTrendPoint(value: unknown): boolean {
  return (
    isRecord(value) &&
    Number.isInteger(value.year) &&
    typeof value.format === 'string' &&
    Number.isInteger(value.matches) &&
    isNullableInteger(value.runs) &&
    isNullableInteger(value.wickets) &&
    isNullableNumber(value.batting_average) &&
    isNullableNumber(value.batting_strike_rate) &&
    isNullableNumber(value.bowling_average) &&
    isNullableNumber(value.bowling_economy_rate) &&
    isNullableNumber(value.bowling_strike_rate) &&
    typeof value.partial === 'boolean'
  )
}

function isHistoricalTrendsResponse(
  value: unknown,
): value is HistoricalTrendsResponse {
  return (
    isRecord(value) &&
    isHistoricalFilters(value.filters) &&
    isHistoricalCoverage(value.coverage) &&
    Array.isArray(value.points) &&
    value.points.every(isHistoricalTrendPoint)
  )
}

function isDismissalItem(value: unknown): boolean {
  return (
    isRecord(value) &&
    typeof value.kind === 'string' &&
    Number.isInteger(value.count) &&
    isNullableNumber(value.share) &&
    isNullableBoolean(value.bowler_credited)
  )
}

function isDismissalAnalyticsResponse(
  value: unknown,
): value is DismissalAnalyticsResponse {
  return (
    isRecord(value) &&
    isHistoricalFilters(value.filters) &&
    isHistoricalCoverage(value.coverage) &&
    Array.isArray(value.items) &&
    value.items.every(isDismissalItem) &&
    Number.isInteger(value.total_dismissals)
  )
}

function buildQueryString(query: HistoricalAnalyticsQuery): string {
  const params = new URLSearchParams()

  if (query.format && isAnalyticsFormat(query.format)) {
    params.set('format', query.format)
  }
  if (typeof query.start_year === 'number' && Number.isInteger(query.start_year)) {
    params.set('start_year', String(query.start_year))
  }
  if (typeof query.end_year === 'number' && Number.isInteger(query.end_year)) {
    params.set('end_year', String(query.end_year))
  }

  const queryString = params.toString()
  return queryString ? `?${queryString}` : ''
}

export async function getHistoricalTrends(
  query: HistoricalAnalyticsQuery = {},
): Promise<HistoricalTrendsResponse> {
  const response = await get<unknown>(
    `/analytics/historical${buildQueryString(query)}`,
  )
  if (!isHistoricalTrendsResponse(response)) {
    throw new Error('Unexpected response format: invalid historical trends payload')
  }
  return response
}

export async function getDismissalAnalytics(
  query: HistoricalAnalyticsQuery = {},
): Promise<DismissalAnalyticsResponse> {
  const response = await get<unknown>(
    `/analytics/historical/dismissals${buildQueryString(query)}`,
  )
  if (!isDismissalAnalyticsResponse(response)) {
    throw new Error(
      'Unexpected response format: invalid dismissal analytics payload',
    )
  }
  return response
}
