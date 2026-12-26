import { describe, expect, it } from 'vitest'
import type { PlayerStatisticsRecord } from '../../types/api'
import {
  buildBattingTrend,
  buildBowlingTrend,
  findStatisticsRecord,
  groupYearlyTotals,
} from './profileData'

function record(
  overrides: Partial<PlayerStatisticsRecord>,
): PlayerStatisticsRecord {
  return {
    player_id: 'p1',
    format: 'test',
    year: null,
    opposition: null,
    venue_id: null,
    venue: null,
    super_over: false,
    matches: null,
    batting_innings: null,
    batting_runs: null,
    batting_runs_complete: null,
    batting_balls_faced: null,
    batting_balls_faced_complete: null,
    batting_outs: null,
    batting_not_outs: null,
    batting_average: null,
    batting_strike_rate: null,
    batting_highest_score: null,
    batting_fifties: null,
    batting_hundreds: null,
    batting_ducks: null,
    batting_fours: null,
    batting_sixes: null,
    batting_boundaries_complete: null,
    bowling_innings: null,
    bowling_legal_balls: null,
    bowling_legal_balls_complete: null,
    bowling_runs_conceded: null,
    bowling_runs_conceded_complete: null,
    bowling_wickets: null,
    bowling_wickets_complete: null,
    bowling_unclassified_dismissals: null,
    bowling_average: null,
    bowling_economy_rate: null,
    bowling_strike_rate: null,
    bowling_maidens: null,
    bowling_maidens_complete: null,
    fielding_innings: null,
    fielding_dismissals: null,
    fielding_catches: null,
    fielding_run_outs: null,
    fielding_stumpings: null,
    ...overrides,
  }
}

describe('findStatisticsRecord', () => {
  it('returns the non-super-over record for the requested format', () => {
    const records = [
      record({ format: 'all', super_over: true, matches: 1 }),
      record({ format: 'all', super_over: false, matches: 10 }),
    ]
    expect(findStatisticsRecord(records, 'all')?.matches).toBe(10)
  })

  it('returns null when no matching record exists', () => {
    expect(findStatisticsRecord([], 'all')).toBeNull()
    expect(findStatisticsRecord(null, 'all')).toBeNull()
  })
})

describe('groupYearlyTotals and buildBattingTrend', () => {
  it('excludes super-over rows and filters to the selected format', () => {
    const records = [
      record({
        format: 'odi',
        year: 2020,
        batting_runs: 500,
        batting_outs: 10,
        batting_balls_faced: 600,
      }),
      record({
        format: 'odi',
        year: 2020,
        super_over: true,
        batting_runs: 999,
        batting_outs: 1,
        batting_balls_faced: 1,
      }),
      record({
        format: 'test',
        year: 2020,
        batting_runs: 100,
        batting_outs: 2,
        batting_balls_faced: 200,
      }),
    ]
    const totals = groupYearlyTotals(records, 'odi')
    expect(totals).toHaveLength(1)
    expect(totals[0].runs).toBe(500)
  })

  it('keeps null averages and strike rates instead of turning them into zero', () => {
    const records = [
      record({
        format: 'test',
        year: 2019,
        batting_runs: 0,
        batting_outs: 0,
        batting_balls_faced: 0,
      }),
    ]
    const [point] = buildBattingTrend(groupYearlyTotals(records, 'test'))
    expect(point.average).toBeNull()
    expect(point.strikeRate).toBeNull()
    expect(point.runs).toBe(0)
  })

  it('keeps only the last five years in ascending order', () => {
    const records = Array.from({ length: 7 }, (_, index) =>
      record({
        format: 'odi',
        year: 2010 + index,
        batting_runs: 100,
        batting_outs: 2,
        batting_balls_faced: 200,
      }),
    )
    const trend = buildBattingTrend(groupYearlyTotals(records, 'odi'))
    expect(trend.map((point) => point.label)).toEqual([
      '2012',
      '2013',
      '2014',
      '2015',
      '2016',
    ])
  })
})

describe('buildBowlingTrend', () => {
  it('uses correct bowling denominators: economy is 6 * runs / legal balls, average is runs / wickets', () => {
    const records = [
      record({
        format: 'test',
        year: 2022,
        bowling_innings: 5,
        bowling_legal_balls: 120,
        bowling_runs_conceded: 80,
        bowling_wickets: 4,
      }),
    ]
    const [point] = buildBowlingTrend(groupYearlyTotals(records, 'test'))
    expect(point.economy).toBeCloseTo(4)
    expect(point.average).toBeCloseTo(20)
    expect(point.wickets).toBe(4)
  })

  it('leaves economy and average null when the denominator is zero', () => {
    const records = [
      record({
        format: 't20i',
        year: 2022,
        bowling_innings: 1,
        bowling_legal_balls: 12,
        bowling_runs_conceded: 10,
        bowling_wickets: 0,
      }),
    ]
    const [point] = buildBowlingTrend(groupYearlyTotals(records, 't20i'))
    expect(point.economy).toBeCloseTo(5)
    expect(point.average).toBeNull()
  })

  it('omits years without any recorded bowling', () => {
    const records = [
      record({
        format: 'odi',
        year: 2020,
        batting_runs: 1000,
        bowling_innings: 0,
      }),
      record({
        format: 'odi',
        year: 2021,
        bowling_innings: 2,
        bowling_legal_balls: 60,
        bowling_runs_conceded: 40,
        bowling_wickets: 3,
      }),
    ]
    const trend = buildBowlingTrend(groupYearlyTotals(records, 'odi'))
    expect(trend.map((point) => point.label)).toEqual(['2021'])
  })
})
