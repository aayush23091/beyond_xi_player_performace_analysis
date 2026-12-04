import type { Player } from '../PlayerExplorer/playerData'

export type PredictionFormat = 'Test' | 'ODI' | 'T20I'
export type VenuePitchCondition =
  | 'Home — Balanced'
  | 'Away — Pace-friendly'
  | 'Away — Spin-friendly'
  | 'Neutral — Batting-friendly'

export interface PredictionRequest {
  playerId: Player['id']
  format: PredictionFormat
  opposition: string
  venuePitch: VenuePitchCondition
}

export interface PredictionResponse {
  source: 'illustrative-demo' | 'model'
  projectedRuns: {
    low: number
    estimate: number
    high: number
  }
  projectedStrikeRate: number
  uncertainty: {
    margin: number
    intervalPercent: number
  }
  historicalInnings: number[]
  featureDrivers: {
    label: string
    weight: number
  }[]
  modelStatus: 'training-pending' | 'ready'
}
