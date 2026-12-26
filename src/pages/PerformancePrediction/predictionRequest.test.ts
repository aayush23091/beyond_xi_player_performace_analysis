import { describe, expect, it } from 'vitest'
import { buildPredictionRequest } from './predictionRequest'
import type { PredictionRequest } from './predictionTypes'

const baseRequest: PredictionRequest = {
  player_id: 'ba607b88',
  format: 'odi',
  match_start_date: '2026-12-15',
  innings_number: 1,
  opposition_team_id: null,
  venue_id: null,
  venue_name: null,
}

describe('buildPredictionRequest', () => {
  it('trims opposition and converts whitespace-only input to null', () => {
    expect(
      buildPredictionRequest({ ...baseRequest, opposition_team_id: '  India  ' })
        .opposition_team_id,
    ).toBe('India')
    expect(
      buildPredictionRequest({ ...baseRequest, opposition_team_id: '   ' })
        .opposition_team_id,
    ).toBeNull()
    expect(
      buildPredictionRequest({ ...baseRequest, opposition_team_id: null })
        .opposition_team_id,
    ).toBeNull()
  })

  it('passes a complete venue pair through without dropping either field', () => {
    const request = buildPredictionRequest({
      ...baseRequest,
      venue_id: 'venue-id-1',
      venue_name: 'Venue One',
    })

    expect(request.venue_id).toBe('venue-id-1')
    expect(request.venue_name).toBe('Venue One')
  })

  it('submits both venue fields null when both are blank', () => {
    const request = buildPredictionRequest({
      ...baseRequest,
      venue_id: '',
      venue_name: '   ',
    })

    expect(request.venue_id).toBeNull()
    expect(request.venue_name).toBeNull()
  })

  it('rejects an incomplete venue pair', () => {
    expect(() =>
      buildPredictionRequest({
        ...baseRequest,
        venue_id: 'venue-id-2',
        venue_name: null,
      }),
    ).toThrow(/provided together/)

    expect(() =>
      buildPredictionRequest({
        ...baseRequest,
        venue_id: null,
        venue_name: 'Venue Two',
      }),
    ).toThrow(/provided together/)
  })
})