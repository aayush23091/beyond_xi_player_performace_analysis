import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../lib/apiClient', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../lib/apiClient')>()
  return {
    ...actual,
    post: vi.fn(),
  }
})

import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { post } from '../../lib/apiClient'
import { requestPrediction } from './predictionService'
import type { PredictionRequest } from './predictionTypes'

const mockedPost = vi.mocked(post)

const baseRequest: PredictionRequest = {
  player_id: 'ba607b88',
  format: 'odi',
  match_start_date: '2026-12-15',
  innings_number: 1,
  opposition_team_id: null,
  venue_id: null,
  venue_name: null,
}

const predictionResponse = {
  prediction_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
  player_id: 'ba607b88',
  format: 'odi',
  predicted_runs: 34.6,
  generated_at: '2026-12-04T15:15:00Z',
  model: {
    model_type: 'sklearn.ensemble.RandomForestRegressor',
    model_version: '2026-12-04',
    artifact_sha256: 'c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917',
    feature_schema_version: 'prediction_features.v1',
  },
  feature_provenance: {
    source_revision: 1,
    history_cutoff_exclusive: '2026-12-02',
    prior_format_innings: 18,
  },
  explanation_status: 'available' as const,
  explanation_error_code: null,
  explanation: {
    method: 'shap_tree',
    output_scale: 'predicted_runs',
    expected_value: 27.1,
    additivity_residual: 0.00001,
    contributions: [
      { feature: 'runs_mean_last_5', feature_value: 34.2, shap_value: 3.8 },
    ],
  },
}

beforeEach(() => {
  mockedPost.mockReset()
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('requestPrediction', () => {
  it('submits the exact backend request contract to the /predictions endpoint relative to the API base URL', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction(baseRequest)

    expect(mockedPost).toHaveBeenCalledTimes(1)
    expect(mockedPost).toHaveBeenCalledWith('/predictions', baseRequest)
  })

  it('does not duplicate the API prefix already present in the base URL', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction(baseRequest)

    const path = mockedPost.mock.calls[0][0] as string
    expect(path.startsWith('/api/v1')).toBe(false)
    expect(path).toBe('/predictions')
  })

  it('sends the format in lowercase as required by the backend', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction({ ...baseRequest, format: 'test' })

    expect(mockedPost).toHaveBeenCalledWith(
      '/predictions',
      expect.objectContaining({ format: 'test' }),
    )
  })

  it('sends the canonical Cricsheet player id', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction({ ...baseRequest, player_id: 'ba607b88' })

    const body = mockedPost.mock.calls[0][1] as PredictionRequest
    expect(body.player_id).toBe('ba607b88')
  })

  it('sends both venue fields null when neither is provided', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction(baseRequest)

    const body = mockedPost.mock.calls[0][1] as PredictionRequest
    expect(body.venue_id).toBeNull()
    expect(body.venue_name).toBeNull()
  })

  it('sends a verified venue id/name pair together', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await requestPrediction({
      ...baseRequest,
      venue_id: '291a7a33',
      venue_name: 'Melbourne Cricket Ground',
    })

    const body = mockedPost.mock.calls[0][1] as PredictionRequest
    expect(body.venue_id).toBe('291a7a33')
    expect(body.venue_name).toBe('Melbourne Cricket Ground')
  })

  it('returns the actual PredictionResponse from the backend', async () => {
    mockedPost.mockResolvedValue(predictionResponse)

    await expect(requestPrediction(baseRequest)).resolves.toEqual(predictionResponse)
  })

  it('does not fabricate a successful prediction when the request fails', async () => {
    mockedPost.mockRejectedValue(new Error('down'))

    await expect(requestPrediction(baseRequest)).rejects.toThrow('down')
  })

  it.each([
    [404, 'Player not found'],
    [409, 'No compatible model'],
    [422, 'Invalid prediction context'],
    [500, 'Model inference failed'],
    [503, 'Model registry unavailable'],
  ] as [number, string][])('propagates a %i ApiError', async (status: number, detail: string) => {
    const error = new ApiError(status, detail)
    mockedPost.mockRejectedValue(error)

    await expect(requestPrediction(baseRequest)).rejects.toMatchObject({
      status,
      detail,
      name: 'ApiError',
    })
  })

  it('propagates network failures as NetworkError', async () => {
    const error = new NetworkError(new Error('connect ECONNREFUSED'))
    mockedPost.mockRejectedValue(error)

    await expect(requestPrediction(baseRequest)).rejects.toMatchObject({
      name: 'NetworkError',
    })
  })

  it('propagates timeouts as TimeoutError', async () => {
    const error = new TimeoutError()
    mockedPost.mockRejectedValue(error)

    await expect(requestPrediction(baseRequest)).rejects.toMatchObject({
      name: 'TimeoutError',
    })
  })
})
