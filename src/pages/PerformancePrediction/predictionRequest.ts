import type { PredictionRequest } from './predictionTypes'

export function normalizeOppositionTeamId(
  value: string | null | undefined,
): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed : null
}

export function buildVenuePair(
  venueId: string | null | undefined,
  venueName: string | null | undefined,
): { venue_id: string | null; venue_name: string | null } {
  const id = venueId && venueId.trim() !== '' ? venueId : null
  const name = venueName && venueName.trim() !== '' ? venueName : null

  if ((id === null) !== (name === null)) {
    throw new Error('Venue ID and venue name must be provided together, or both left blank.')
  }

  return { venue_id: id, venue_name: name }
}

export function buildPredictionRequest(request: PredictionRequest): PredictionRequest {
  return {
    ...request,
    opposition_team_id: normalizeOppositionTeamId(request.opposition_team_id),
    ...buildVenuePair(request.venue_id, request.venue_name),
  }
}