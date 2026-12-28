import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../lib/env', () => ({
  getApiBaseUrl: () => 'http://127.0.0.1:8000/api/v1',
}))

import { requestPrediction } from './predictionService'
import type { PredictionRequest } from './predictionTypes'

const baseRequest: PredictionRequest = {
  player_id: 'ba607b88',
  format: 'odi',
  match_start_date: '2026-12-30',
  innings_number: 1,
  opposition_team_id: null,
  venue_id: null,
  venue_name: null,
}

const backendPayload = {
  prediction_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
  player_id: 'ba607b88',
  format: 'odi',
  predicted_runs: 49.086754327774216,
  generated_at: '2026-12-28T07:17:47.291795Z',
  model: {
    model_type: 'sklearn.ensemble.RandomForestRegressor',
    model_version: '2026-12-04',
    artifact_sha256: 'c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917',
    feature_schema_version: 'prediction_features.v1',
  },
  feature_provenance: {
    source_revision: 1,
    history_cutoff_exclusive: '2026-12-30',
    prior_format_innings: 357,
  },
  explanation_status: 'available',
  explanation_error_code: null,
  explanation: {
    method: 'shap_tree',
    output_scale: 'predicted_runs',
    expected_value: 24.06,
    additivity_residual: 0.00002,
    contributions: [
      { feature: 'numeric__runs_mean_last_5', feature_value: 17.2, shap_value: -0.28 },
    ],
  },
}

let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('requestPrediction through the real apiClient', () => {
  it('POSTs to the exact /api/v1/predictions URL without duplicating the prefix', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(backendPayload), {
        status: 201,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await requestPrediction(baseRequest)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe('http://127.0.0.1:8000/api/v1/predictions')
    expect(String(url)).not.toContain('/api/v1/api/v1')
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({ 'Content-Type': 'application/json' })
    expect(JSON.parse(init.body)).toEqual(baseRequest)
  })

  it('returns the parsed real prediction response including SHAP explanation', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(backendPayload), {
        status: 201,
        headers: { 'content-type': 'application/json' },
      }),
    )

    const result = await requestPrediction(baseRequest)

    expect(result.predicted_runs).toBeCloseTo(49.086754, 5)
    expect(result.model.model_type).toBe('sklearn.ensemble.RandomForestRegressor')
    expect(result.explanation_status).toBe('available')
    expect(result.explanation?.contributions).toHaveLength(1)
  })

  it('propagates backend 422 validation errors with the detail', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          detail: 'match_start_date must be later than the latest ingested source match end date (2026-12-02)',
        }),
        { status: 422, headers: { 'content-type': 'application/json' } },
      ),
    )

    await expect(requestPrediction(baseRequest)).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      detail: expect.stringContaining('match_start_date must be later than'),
    })
  })
})
