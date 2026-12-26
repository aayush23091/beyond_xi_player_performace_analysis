import type { PlayerStatisticsRecord } from '../../types/api'

export type ProfileFormat = 'Test' | 'ODI' | 'T20I'
export type BattingMetric = 'Average' | 'Strike Rate' | 'Runs'
export type BowlingMetric = 'Wickets' | 'Economy' | 'Average'

export const profileFormats: ProfileFormat[] = ['Test', 'ODI', 'T20I']
export const battingMetrics: BattingMetric[] = ['Average', 'Strike Rate', 'Runs']
export const bowlingMetrics: BowlingMetric[] = ['Wickets', 'Economy', 'Average']

export type ProfileFormatKey = 'test' | 'odi' | 't20i'

export const formatKeyByProfile: Record<ProfileFormat, ProfileFormatKey> = {
  Test: 'test',
  ODI: 'odi',
  T20I: 't20i',
}

export interface TrendPoint {
  label: string
  average: number | null
  strikeRate: number | null
  runs: number | null
}

export interface BowlingTrendPoint {
  label: string
  wickets: number | null
  economy: number | null
  average: number | null
}

/**
 * The non-super-over statistics record for one format.
 *
 * The unfiltered career response (``format: 'all'``) and the format-filtered
 * response (``format: 'test' | 'odi' | 't20i'``) share this shape. Records
 * flagged ``super_over`` are never used for profile figures.
 */
export function findStatisticsRecord(
  records: PlayerStatisticsRecord[] | null,
  format: 'all' | ProfileFormatKey,
): PlayerStatisticsRecord | null {
  if (!records) return null
  return (
    records.find(
      (item) => item.format === format && item.super_over === false,
    ) ?? null
  )
}

export interface YearlyTotals {
  year: number
  runs: number | null
  outs: number | null
  balls: number | null
  wickets: number | null
  legalBalls: number | null
  runsConceded: number | null
}

/**
 * Sum yearly rows for one format by year.
 *
 * Yearly rows are per-format, so a single-format series is already grouped by
 * year. Sums only combine non-null values; a year contributes ``null`` (not
 * zero) when none of its rows had a value, and mixed-completeness years are
 * not turned into zero. Super-over rows are excluded.
 */
export function groupYearlyTotals(
  records: PlayerStatisticsRecord[] | null,
  format: ProfileFormatKey | null,
): YearlyTotals[] {
  if (!records) return []

  const byYear = new Map<
    number,
    {
      runs: number | null
      outs: number | null
      balls: number | null
      wickets: number | null
      legalBalls: number | null
      runsConceded: number | null
    }
  >()

  for (const item of records) {
    if (item.super_over !== false) continue
    if (item.year == null) continue
    if (format !== null && item.format !== format) continue

    const current = byYear.get(item.year) ?? {
      runs: null,
      outs: null,
      balls: null,
      wickets: null,
      legalBalls: null,
      runsConceded: null,
    }

    const add = (left: number | null, right: number | null) =>
      left == null && right == null
        ? null
        : (left ?? 0) + (right ?? 0)

    current.runs = add(current.runs, item.batting_runs)
    current.outs = add(current.outs, item.batting_outs)
    current.balls = add(current.balls, item.batting_balls_faced)
    current.wickets = add(current.wickets, item.bowling_wickets)
    current.legalBalls = add(current.legalBalls, item.bowling_legal_balls)
    current.runsConceded = add(current.runsConceded, item.bowling_runs_conceded)
    byYear.set(item.year, current)
  }

  return [...byYear.entries()]
    .sort(([left], [right]) => left - right)
    .map(([year, totals]) => ({ year, ...totals }))
}

/**
 * Batting trend points from yearly totals.
 *
 * Average is ``runs / outs`` and strike rate is ``100 * runs / balls``; each
 * is ``null`` when its denominator is zero or either input is missing, so an
 * incomplete year is shown as a gap rather than zero.
 */
export function buildBattingTrend(
  totals: YearlyTotals[],
  limit = 5,
): TrendPoint[] {
  return totals.slice(-limit).map((totalsForYear) => {
    const average =
      totalsForYear.runs != null &&
        totalsForYear.outs != null &&
        totalsForYear.outs > 0
        ? totalsForYear.runs / totalsForYear.outs
        : null
    const strikeRate =
      totalsForYear.runs != null &&
        totalsForYear.balls != null &&
        totalsForYear.balls > 0
        ? (totalsForYear.runs / totalsForYear.balls) * 100
        : null
    return {
      label: String(totalsForYear.year),
      average,
      strikeRate,
      runs: totalsForYear.runs,
    }
  })
}

/**
 * Bowling trend points from yearly totals.
 *
 * Economy is ``6 * runs conceded / legal balls`` and average is
 * ``runs conceded / wickets``; both are ``null`` for zero denominators or
 * missing inputs. Only years with at least one recorded bowling innings
 * (legal balls or wickets) are kept so non-bowling years are not plotted as
 * zero.
 */
export function buildBowlingTrend(
  totals: YearlyTotals[],
  limit = 5,
): BowlingTrendPoint[] {
  return totals
    .filter(
      (totalsForYear) =>
        (totalsForYear.legalBalls ?? 0) > 0 ||
        (totalsForYear.wickets ?? 0) > 0,
    )
    .slice(-limit)
    .map((totalsForYear) => {
      const economy =
        totalsForYear.runsConceded != null &&
          totalsForYear.legalBalls != null &&
          totalsForYear.legalBalls > 0
          ? (6 * totalsForYear.runsConceded) / totalsForYear.legalBalls
          : null
      const average =
        totalsForYear.runsConceded != null &&
          totalsForYear.wickets != null &&
          totalsForYear.wickets > 0
          ? totalsForYear.runsConceded / totalsForYear.wickets
          : null
      return {
        label: String(totalsForYear.year),
        wickets: totalsForYear.wickets,
        economy,
        average,
      }
    })
}
