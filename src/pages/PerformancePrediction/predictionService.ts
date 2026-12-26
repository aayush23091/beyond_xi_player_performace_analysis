import { post } from '../../lib/apiClient'
import type { PredictionRequest, PredictionResponse } from './predictionTypes'

export async function requestPrediction(
  request: PredictionRequest,
): Promise<PredictionResponse> {
  return post<PredictionResponse>('/api/v1/predictions', request)
}
