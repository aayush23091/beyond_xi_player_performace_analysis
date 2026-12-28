import { describe, expect, it } from 'vitest'
import { buildShapFeatureImpacts } from './shapExplanation'

describe('buildShapFeatureImpacts', () => {
  it('folds transformed preprocessor names into one row per raw predictor', () => {
    const impacts = buildShapFeatureImpacts([
      { feature: 'numeric__runs_mean_last_5', feature_value: 34.2, shap_value: 3.2 },
      { feature: 'numeric__missingindicator_runs_mean_last_5', feature_value: 0, shap_value: 0.6 },
      { feature: 'numeric__career_average_before', feature_value: 52.4, shap_value: -1.2 },
      { feature: 'categorical__venue_id_291a7a33', feature_value: 1, shap_value: 0.1 },
      {
        feature: 'categorical__opposition_team_id_Australia',
        feature_value: 1,
        shap_value: -0.4,
      },
    ])

    expect(impacts.map((impact) => impact.label)).toEqual([
      'Runs mean · last 5',
      'Career average',
      'Opposition',
      'Venue',
    ])
    const runs = impacts[0]
    expect(runs.shapValue).toBeCloseTo(3.8, 10)
    expect(impacts[1].shapValue).toBeCloseTo(-1.2, 10)
  })

  it('preserves the total SHAP sum after grouping', () => {
    const contributions = [
      { feature: 'numeric__runs_mean_last_5', feature_value: 1, shap_value: 0.7 },
      { feature: 'numeric__runs_mean_last_10', feature_value: 2, shap_value: -0.3 },
      { feature: 'categorical__venue_name_MCG', feature_value: 1, shap_value: 0.2 },
      { feature: 'categorical__venue_name_Lords', feature_value: 0, shap_value: -0.05 },
    ]
    const impacts = buildShapFeatureImpacts(contributions)
    const groupedSum = impacts.reduce((sum, impact) => sum + impact.shapValue, 0)
    const originalSum = contributions.reduce((sum, item) => sum + item.shap_value, 0)

    expect(groupedSum).toBeCloseTo(originalSum, 10)
    expect(impacts[0].label).toBe('Runs mean · last 5')
  })

  it('sorts by absolute impact and excludes zero contributions', () => {
    const impacts = buildShapFeatureImpacts([
      { feature: 'numeric__runs_mean_last_5', feature_value: 1, shap_value: 0.4 },
      { feature: 'numeric__career_average_before', feature_value: 1, shap_value: -2.2 },
      { feature: 'numeric__prior_format_innings', feature_value: 1, shap_value: 0 },
    ])

    expect(impacts).toHaveLength(2)
    expect(impacts[0].label).toBe('Career average')
    expect(impacts[1].label).toBe('Runs mean · last 5')
  })

  it('folds venue_id and venue_name buckets into a single Venue row', () => {
    const impacts = buildShapFeatureImpacts([
      { feature: 'categorical__venue_id_291a7a33', feature_value: 0, shap_value: -0.01 },
      { feature: 'categorical__venue_name_Basin Reserve', feature_value: 0, shap_value: -0.11 },
      { feature: 'numeric__venue_runs_mean_before', feature_value: 30.1, shap_value: 0.5 },
    ])

    const venueRows = impacts.filter((impact) => impact.label === 'Venue')
    expect(venueRows).toHaveLength(1)
    expect(venueRows[0].shapValue).toBeCloseTo(-0.12, 10)
    expect(impacts.some((impact) => impact.label === 'Venue · runs mean')).toBe(true)
  })

  it('handles an empty explanation', () => {
    expect(buildShapFeatureImpacts([])).toEqual([])
  })
})
