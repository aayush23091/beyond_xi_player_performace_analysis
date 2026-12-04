import type { CricketFormat } from '../../components/layout/FormatSelector'

export type HistoricalFormat = CricketFormat
export type HistoricalPeriod = '1990–2024' | '2000–2024' | '2015–2024'

export interface EraRecord {
  era: string
  startYear: number
  format: Exclude<HistoricalFormat, 'All Formats'>
  country: string
  battingAverage: number
  strikeRate: number
  openingRate: number
  middleRate: number
  closingRate: number
  caught: number
  bowled: number
  lbw: number
  runOut: number
  paceEconomy: number
  spinEconomy: number
  paceBowlingAverage: number
  spinBowlingAverage: number
  firstInningsScore: number
}

export interface BenchmarkRow {
  player: string
  country: string
  format: Exclude<HistoricalFormat, 'All Formats'>
  era: string
  metric: string
  value: string
}

export const periods: HistoricalPeriod[] = ['1990–2024', '2000–2024', '2015–2024']
export const countries = ['India', 'England', 'Australia', 'South Africa', 'New Zealand']

const eras = [
  { label: '1990–94', start: 1990 },
  { label: '1995–99', start: 1995 },
  { label: '2000–04', start: 2000 },
  { label: '2005–09', start: 2005 },
  { label: '2010–14', start: 2010 },
  { label: '2015–19', start: 2015 },
  { label: '2020–24', start: 2020 },
]

const formatAdjustments = {
  Test: { average: 8, strikeRate: 0, economy: -1.5, phase: -0.5 },
  ODI: { average: 0, strikeRate: 20, economy: 0, phase: 1.1 },
  T20I: { average: -8, strikeRate: 48, economy: 2.2, phase: 4.4 },
} as const

const countryAdjustments = [0.8, -0.4, 0.5, -0.8, 0.2]

export const illustrativeRecords: EraRecord[] = eras.flatMap((era, eraIndex) =>
  (['Test', 'ODI', 'T20I'] as const).flatMap((format) =>
    countries.map((country, countryIndex) => {
      const adjustment = formatAdjustments[format]
      const countryEffect = countryAdjustments[countryIndex]
      return {
        era: era.label,
        startYear: era.start,
        format,
        country,
        battingAverage: Number(
          (34.8 + eraIndex * 1.25 + adjustment.average * 0.42 + countryEffect).toFixed(1),
        ),
        strikeRate: Number(
          (61 + eraIndex * 4.7 + adjustment.strikeRate + countryEffect * 2).toFixed(1),
        ),
        openingRate: Number(
          (2.8 + eraIndex * 0.13 + adjustment.phase + countryIndex * 0.08).toFixed(1),
        ),
        middleRate: Number(
          (3.4 + eraIndex * 0.15 + adjustment.phase + countryIndex * 0.07).toFixed(1),
        ),
        closingRate: Number(
          (4.1 + eraIndex * 0.21 + adjustment.phase + countryIndex * 0.1).toFixed(1),
        ),
        caught: 58 - countryIndex,
        bowled: 18 + (countryIndex % 2),
        lbw: 15 + (countryIndex % 3),
        runOut: 100 - (58 - countryIndex) - (18 + (countryIndex % 2)) - (15 + (countryIndex % 3)),
        paceEconomy: Number(
          (4.8 + adjustment.economy - eraIndex * 0.09 + countryIndex * 0.06).toFixed(1),
        ),
        spinEconomy: Number(
          (5.2 + adjustment.economy - eraIndex * 0.07 + countryIndex * 0.05).toFixed(1),
        ),
        paceBowlingAverage: Number(
          (28.4 + eraIndex * 0.35 + countryIndex * 0.7 + adjustment.average * 0.08).toFixed(1),
        ),
        spinBowlingAverage: Number(
          (33.2 + eraIndex * 0.28 + countryIndex * 0.55 + adjustment.average * 0.06).toFixed(1),
        ),
        firstInningsScore: Number(
          (
            (format === 'Test' ? 286 : format === 'ODI' ? 274 : 166) +
            eraIndex * (format === 'T20I' ? 1.1 : 2.8) +
            countryIndex * 4.5
          ).toFixed(0),
        ),
      }
    }),
  ),
)

export const benchmarkRows: BenchmarkRow[] = [
  { player: 'Virat Kohli', country: 'India', format: 'Test', era: '2015–2019', metric: 'Key metric (sample)', value: '58.1 avg' },
  { player: 'Joe Root', country: 'England', format: 'Test', era: '2020–2024', metric: 'Key metric (sample)', value: '50.6 avg' },
  { player: 'Jasprit Bumrah', country: 'India', format: 'Test', era: '2020–2024', metric: 'Key metric (sample)', value: '20.6 bowl avg' },
  { player: 'Pat Cummins', country: 'Australia', format: 'Test', era: '2015–2024', metric: 'Key metric (sample)', value: '474 wickets' },
]

export function getRecords(
  format: HistoricalFormat,
  period: HistoricalPeriod,
  country?: string,
): EraRecord[] {
  const minYear = period === '1990–2024' ? 1990 : period === '2000–2024' ? 2000 : 2015
  return illustrativeRecords.filter(
    (record) =>
      record.startYear >= minYear &&
      (format === 'All Formats' || record.format === format) &&
      (!country || record.country === country),
  )
}

export function getMean(
  records: EraRecord[],
  metric: 'battingAverage' | 'strikeRate',
): number {
  if (!records.length) return 0
  return Number(
    (records.reduce((total, record) => total + record[metric], 0) / records.length).toFixed(1),
  )
}

export function getTrendRecords(
  format: HistoricalFormat,
  period: HistoricalPeriod,
  country?: string,
): Array<{ era: string; strikeRate: number; battingAverage: number }> {
  const records = getRecords(format, period, country)
  const labels = [...new Set(records.map((record) => record.era))]
  return labels.map((era) => {
    const eraRecords = records.filter((record) => record.era === era)
    return {
      era,
      strikeRate: getMean(eraRecords, 'strikeRate'),
      battingAverage: getMean(eraRecords, 'battingAverage'),
    }
  })
}

export function getPhaseRates(
  format: HistoricalFormat,
  period: HistoricalPeriod,
  country?: string,
): Array<{ phase: string; rate: number }> {
  const records = getRecords(format, period, country)
  return ([
    ['Opening', 'openingRate'],
    ['Middle', 'middleRate'],
    ['Closing', 'closingRate'],
  ] as const).map(([phase, metric]) => ({
    phase,
    rate: records.length
      ? Number(
          (records.reduce((total, record) => total + record[metric], 0) / records.length).toFixed(1),
        )
      : 0,
  }))
}

export function getDismissalShares(
  format: HistoricalFormat,
  period: HistoricalPeriod,
  country?: string,
): Array<{ type: string; value: number; color: string }> {
  const records = getRecords(format, period, country)
  const metrics = [
    { type: 'Caught', key: 'caught', color: 'var(--color-forest)' },
    { type: 'Bowled', key: 'bowled', color: 'var(--color-sage)' },
    { type: 'LBW', key: 'lbw', color: 'var(--color-bronze)' },
    { type: 'Run out / Other', key: 'runOut', color: 'var(--color-stone)' },
  ] as const
  return metrics.map(({ type, key, color }) => ({
    type,
    color,
    value: records.length
      ? Math.round(records.reduce((total, record) => total + record[key], 0) / records.length)
      : 0,
  }))
}

export function getCountryBaselines(
  format: HistoricalFormat,
  period: HistoricalPeriod,
): Array<{ country: string; rate: number }> {
  return countries.map((country) => {
    const records = getRecords(format, period, country)
    return {
      country,
      rate: Number(
        (
          records.reduce((total, record) => total + record.firstInningsScore, 0) /
          Math.max(records.length, 1)
        ).toFixed(0),
      ),
    }
  })
}

export function getEconomyByCountry(
  format: HistoricalFormat,
  period: HistoricalPeriod,
  country?: string,
): Array<{
  country: string
  paceEconomy: number
  spinEconomy: number
  paceBowlingAverage: number
  spinBowlingAverage: number
}> {
  const records = getRecords(format, period, country)
  const selectedCountries = country ? [country] : countries
  return selectedCountries.map((team) => {
    const teamRecords = records.filter((record) => record.country === team)
    const mean = (
      key: 'paceEconomy' | 'spinEconomy' | 'paceBowlingAverage' | 'spinBowlingAverage',
    ) =>
      teamRecords.length
        ? Number(
            (teamRecords.reduce((total, record) => total + record[key], 0) / teamRecords.length).toFixed(1),
          )
        : 0
    return {
      country: team,
      paceEconomy: mean('paceEconomy'),
      spinEconomy: mean('spinEconomy'),
      paceBowlingAverage: mean('paceBowlingAverage'),
      spinBowlingAverage: mean('spinBowlingAverage'),
    }
  })
}
