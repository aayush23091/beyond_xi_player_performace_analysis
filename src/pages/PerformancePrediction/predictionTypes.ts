import type {
  MatchFormat,
  PredictionRequest as ApiPredictionRequest,
  PredictionResponse as ApiPredictionResponse,
} from '../../types/api'
import { toDirectoryPlayer, type DirectoryPlayer } from '../PlayerExplorer/playerIdentity'

export type PredictionFormat = MatchFormat

export type PredictionRequest = ApiPredictionRequest
export type PredictionResponse = ApiPredictionResponse

export interface PredictionFormatOption {
  value: PredictionFormat
  label: string
}

export const predictionFormats: PredictionFormatOption[] = [
  { value: 'test', label: 'Test' },
  { value: 'odi', label: 'ODI' },
  { value: 't20i', label: 'T20I' },
]

export function formatPredictionFormat(value: PredictionFormat): string {
  return value.charAt(0).toUpperCase() + value.slice(1)
}

export function formatDirectoryPlayer(player: DirectoryPlayer): string {
  return player.displayName || player.id
}

export { toDirectoryPlayer, type DirectoryPlayer }
