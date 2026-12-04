import type { PredictionRequest, PredictionResponse } from './predictionTypes'

export const illustrativePrediction: PredictionResponse = {
  source: 'illustrative-demo',
  projectedRuns: {
    low: 54,
    estimate: 63,
    high: 72,
  },
  projectedStrikeRate: 92.4,
  uncertainty: {
    margin: 14.2,
    intervalPercent: 80,
  },
  historicalInnings: [64, 24, 104, 45, 76],
  featureDrivers: [
    { label: 'Recent 10-innings form', weight: 34 },
    { label: 'Career format baseline', weight: 26 },
    { label: 'Venue & pitch profile', weight: 19 },
    { label: 'Opposition bowling matchup', weight: 13 },
    { label: 'Home / away split', weight: 8 },
  ],
  modelStatus: 'training-pending',
}

export async function requestPrediction(
  request: PredictionRequest,
): Promise<PredictionResponse> {
  void request
  await new Promise<void>((resolve) => window.setTimeout(resolve, 250))
  return illustrativePrediction
}
