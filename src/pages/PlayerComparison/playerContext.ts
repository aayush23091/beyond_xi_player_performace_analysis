import { ApiError } from '../../lib/apiClient'
import { getPlayerDetail } from '../../services/players'
import type { PlayerDirectoryItem, PlayerResponse } from '../../types/api'
import { toDirectoryPlayer } from '../PlayerExplorer/playerIdentity'

/**
 * Canonical player option shared by the Player Comparison pickers and the
 * Performance Prediction player field. Always keyed by the backend's canonical
 * ``player_id`` — never by display name.
 */
export interface ComparisonPlayerOption {
  player_id: string
  displayName: string
  source_names: string[]
  /** Verified role metadata from the player API; null when the source has none. */
  playing_role?: string | null
}

/**
 * Normalise a player identifier coming from route state / query parameters.
 * Blank or whitespace-only values are treated as "no contextual player".
 */
export function normalizeContextPlayerId(
  value: string | null | undefined,
): string | null {
  if (value == null) return null
  const trimmed = value.trim()
  return trimmed.length > 0 ? trimmed : null
}

/**
 * Map a backend player payload (directory item or detail response) to the
 * option shape used by the pickers. The canonical ``player_id`` and the
 * display name derived from ``source_names`` are preserved as-is.
 */
export function toComparisonPlayerOption(
  item: PlayerDirectoryItem | PlayerResponse,
): ComparisonPlayerOption {
  const directoryPlayer = toDirectoryPlayer(item)
  return {
    player_id: directoryPlayer.player_id,
    displayName: directoryPlayer.displayName,
    source_names: directoryPlayer.source_names,
    playing_role: directoryPlayer.playing_role ?? null,
  }
}

/**
 * Resolve a canonical ``player_id`` to a picker option using the existing
 * player detail endpoint. Returns ``null`` when the backend reports the player
 * does not exist (HTTP 404); other failures are re-thrown so callers can show
 * a lookup-error state and still allow manual selection.
 */
export async function resolveContextPlayer(
  playerId: string,
): Promise<ComparisonPlayerOption | null> {
  const normalized = normalizeContextPlayerId(playerId)
  if (!normalized) return null
  try {
    const detail = await getPlayerDetail(normalized)
    return toComparisonPlayerOption(detail)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null
    }
    throw error
  }
}
