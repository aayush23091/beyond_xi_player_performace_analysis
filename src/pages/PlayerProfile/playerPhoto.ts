import type { PlayerResponse } from '../../types/api'

// Hosts that may serve a verified player photograph. The backend only stores
// Wikimedia-hosted URLs resolved from Wikidata P18; this list is a defensive
// check so an invalid or foreign URL falls back to the initials avatar.
const PHOTO_HOSTS = new Set([
  'upload.wikimedia.org',
  'thumb.wikimedia.org',
  'commons.wikimedia.org',
])

/**
 * Whether a photo URL is safe to render as an image source.
 *
 * Returns ``false`` for null/empty values, malformed URLs, non-HTTPS URLs and
 * hosts outside Wikimedia, so the UI never attempts to load an unverified
 * external image or shows a broken-image icon.
 */
export function isValidPhotoUrl(value: string | null | undefined): value is string {
  if (!value || typeof value !== 'string') return false
  let parsed: URL
  try {
    parsed = new URL(value.trim())
  } catch {
    return false
  }
  if (parsed.protocol !== 'https:') return false
  return PHOTO_HOSTS.has(parsed.hostname.toLowerCase())
}

export interface PhotoCredit {
  attribution: string | null
  license: string | null
  licenseUrl: string | null
  sourceUrl: string | null
  sourceName: string
}

/**
 * Build the attribution/credit data for a verified photo, or ``null`` when the
 * player has no verified photo.
 */
export function photoCreditFor(
  player: Pick<
    PlayerResponse,
    | 'photo_url'
    | 'photo_source'
    | 'photo_source_url'
    | 'photo_license'
    | 'photo_license_url'
    | 'photo_attribution'
  > | null | undefined,
): PhotoCredit | null {
  if (!player || !isValidPhotoUrl(player.photo_url)) return null
  return {
    attribution: player.photo_attribution ?? null,
    license: player.photo_license ?? null,
    licenseUrl:
      player.photo_license_url &&
        /^https?:\/\//i.test(player.photo_license_url)
        ? player.photo_license_url
        : null,
    sourceUrl:
      player.photo_source_url &&
        /^https?:\/\//i.test(player.photo_source_url)
        ? player.photo_source_url
        : null,
    sourceName:
      player.photo_source === 'commons.wikimedia.org'
        ? 'Wikimedia Commons'
        : (player.photo_source ?? 'Wikimedia Commons'),
  }
}
