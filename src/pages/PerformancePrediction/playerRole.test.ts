import { describe, expect, it } from 'vitest'
import { normalizePlayerRole, planPredictionTargets } from './playerRole'

/**
 * These values mirror the canonical `playing_role` output produced by
 * `backend/app/services/player_profile.py::normalize_playing_role` and the
 * compound forms observed in the live `beyond_xi.players` collection.
 */
describe('normalizePlayerRole', () => {
  it.each([
    'Batter',
    'Opening batter',
    'Top-order batter',
    'Middle-order batter',
  ])('classifies batting-focused role %s as batter', (role) => {
    const result = normalizePlayerRole(role)
    expect(result.category).toBe('batter')
    expect(result.hasVerifiedRole).toBe(true)
  })

  it.each([
    'Bowler',
    'Fast bowler',
    'Medium pacer',
    'Spin bowler',
  ])('classifies bowling-focused role %s as bowler', (role) => {
    const result = normalizePlayerRole(role)
    expect(result.category).toBe('bowler')
    expect(result.hasVerifiedRole).toBe(true)
  })

  it.each(['All-rounder', 'Batting all-rounder', 'Bowling all-rounder'])(
    'classifies %s as all-rounder',
    (role) => {
      const result = normalizePlayerRole(role)
      expect(result.category).toBe('all-rounder')
      expect(result.hasVerifiedRole).toBe(true)
    },
  )

  it('treats the compound wicketkeeper all-rounder value as an all-rounder', () => {
    // Observed in the live database: "Wicketkeeper-batter / All-rounder".
    const result = normalizePlayerRole('Wicketkeeper-batter / All-rounder')
    expect(result.category).toBe('all-rounder')
    expect(result.hasVerifiedRole).toBe(true)
  })

  it.each(['Wicketkeeper', 'Wicketkeeper-batter', 'Batter / Wicketkeeper'])(
    'classifies %s as wicketkeeper (batting-focused)',
    (role) => {
      const result = normalizePlayerRole(role)
      expect(result.category).toBe('wicketkeeper')
      expect(result.hasVerifiedRole).toBe(true)
    },
  )

  it('classifies missing, null and blank roles as unknown without a verified role', () => {
    for (const value of [null, undefined, '', '   ']) {
      const result = normalizePlayerRole(value)
      expect(result.category).toBe('unknown')
      expect(result.hasVerifiedRole).toBe(false)
      expect(result.label).toBe('Role unknown')
    }
  })

  it('preserves an unrecognized verified value verbatim and marks it unknown', () => {
    const result = normalizePlayerRole('Utility fielder')
    expect(result.category).toBe('unknown')
    expect(result.hasVerifiedRole).toBe(true)
    expect(result.label).toBe('Utility fielder')
  })

  it('does not classify a bowler from an unrelated substring', () => {
    // "bowler" must be a whole token; "bowlerish" is not matched.
    expect(normalizePlayerRole('bowlerish').category).toBe('unknown')
  })
})

describe('planPredictionTargets', () => {
  it('keeps predicted runs as the primary target for batters', () => {
    const plan = planPredictionTargets(normalizePlayerRole('Batter'))
    expect(plan.primary).toBe('runs')
    expect(plan.secondary).toBeNull()
    expect(plan.missingWicketPrediction).toBe(false)
  })

  it('uses batting runs as the primary target for wicketkeepers', () => {
    const plan = planPredictionTargets(normalizePlayerRole('Wicketkeeper-batter'))
    expect(plan.primary).toBe('runs')
    expect(plan.secondary).toBeNull()
    expect(plan.missingWicketPrediction).toBe(false)
  })

  it('makes wickets the primary target for bowlers and flags the missing model', () => {
    const plan = planPredictionTargets(normalizePlayerRole('Bowler'))
    expect(plan.primary).toBe('wickets')
    expect(plan.secondary).toBeNull()
    expect(plan.missingWicketPrediction).toBe(true)
  })

  it('requests both targets for all-rounders and flags the missing wicket model', () => {
    const plan = planPredictionTargets(normalizePlayerRole('All-rounder'))
    expect(plan.primary).toBe('runs')
    expect(plan.secondary).toBe('wickets')
    expect(plan.missingWicketPrediction).toBe(true)
  })

  it('preserves the existing runs default for unknown roles', () => {
    const plan = planPredictionTargets(normalizePlayerRole(null))
    expect(plan.primary).toBe('runs')
    expect(plan.secondary).toBeNull()
    expect(plan.missingWicketPrediction).toBe(false)
  })
})
