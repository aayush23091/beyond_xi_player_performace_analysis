import type { SHAPContribution } from '../../types/api'

export interface ShapFeatureImpact {
  key: string
  label: string
  shapValue: number
  /** Signed share of total attribution magnitude, 0-100. */
  share: number
}

const CATEGORICAL_PREFIX = 'categorical__'
const NUMERIC_PREFIX = 'numeric__'
const MISSING_PREFIX = 'missingindicator_'

/**
 * Human-readable labels for the raw predictors that can surface in a SHAP
 * explanation. The backend returns transformed preprocessor column names
 * (e.g. `numeric__runs_mean_last_5`, `categorical__venue_id_291a7a33`,
 * `numeric__missingindicator_strike_rate_last_5`). We fold those back into one
 * row per raw predictor so the chart stays legible.
 */
const FEATURE_LABELS: Record<string, string> = {
  runs_mean_last_5: 'Runs mean · last 5',
  runs_mean_last_10: 'Runs mean · last 10',
  runs_stddev_last_5: 'Runs std dev · last 5',
  runs_stddev_last_10: 'Runs std dev · last 10',
  runs_variance_last_5: 'Runs variance · last 5',
  runs_variance_last_10: 'Runs variance · last 10',
  strike_rate_last_5: 'Strike rate · last 5',
  strike_rate_last_10: 'Strike rate · last 10',
  career_average_before: 'Career average',
  career_strike_rate_before: 'Career strike rate',
  prior_runs_last_innings: 'Last innings runs',
  prior_format_innings: 'Prior format innings',
  prior_format_runs: 'Prior format runs',
  prior_format_outs: 'Prior dismissals',
  prior_format_balls_faced: 'Prior balls faced',
  days_since_previous_same_format_innings: 'Days since last innings',
  innings_number: 'Innings number',
  opposition_team_id: 'Opposition',
  opposition_innings_before: 'Opposition · innings played',
  opposition_runs_mean_before: 'Opposition · runs mean',
  venue: 'Venue',
  venue_id: 'Venue',
  venue_name: 'Venue',
  venue_innings_before: 'Venue · innings played',
  venue_runs_mean_before: 'Venue · runs mean',
}

function humanizeRawName(name: string): string {
  return name
    .replace(/^missingindicator_/, '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase())
}

function rawPredictorName(feature: string): string {
  if (feature.startsWith(CATEGORICAL_PREFIX)) {
    const rest = feature.slice(CATEGORICAL_PREFIX.length)
    // venue_id and venue_name are two columns of one venue input; fold them
    // (and all their one-hot buckets) into a single "Venue" row.
    if (rest.startsWith('venue_id_') || rest.startsWith('venue_name_')) return 'venue'
    if (rest.startsWith('opposition_team_id_')) return 'opposition_team_id'
    const underscore = rest.indexOf('_')
    return underscore === -1 ? rest : rest.slice(0, underscore)
  }

  if (feature.startsWith(NUMERIC_PREFIX)) {
    const rest = feature.slice(NUMERIC_PREFIX.length)
    if (rest.startsWith(MISSING_PREFIX)) return rest.slice(MISSING_PREFIX.length)
    return rest
  }

  return feature
}

/**
 * Fold transformed SHAP contributions into one impact row per raw predictor.
 * Contributions are summed exactly, so the grouped chart still reconstructs
 * `expected_value + sum(shap) ~= predicted_runs`.
 */
export function buildShapFeatureImpacts(
  contributions: SHAPContribution[],
): ShapFeatureImpact[] {
  const groups = new Map<string, number>()

  for (const contribution of contributions) {
    const raw = rawPredictorName(contribution.feature)
    groups.set(raw, (groups.get(raw) ?? 0) + contribution.shap_value)
  }

  const totalMagnitude = [...groups.values()].reduce(
    (sum, value) => sum + Math.abs(value),
    0,
  )

  return [...groups.entries()]
    .filter(([, shapValue]) => Math.abs(shapValue) > 1e-9)
    .map(([raw, shapValue]) => ({
      key: raw,
      label: FEATURE_LABELS[raw] ?? humanizeRawName(raw),
      shapValue,
      share: totalMagnitude > 0 ? (Math.abs(shapValue) / totalMagnitude) * 100 : 0,
    }))
    .sort((a, b) => Math.abs(b.shapValue) - Math.abs(a.shapValue))
}
