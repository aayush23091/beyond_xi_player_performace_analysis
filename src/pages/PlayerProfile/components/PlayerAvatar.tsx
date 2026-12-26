import { useState } from 'react'
import { isValidPhotoUrl, photoCreditFor } from '../playerPhoto'
import type { PlayerResponse } from '../../../types/api'

interface PlayerAvatarProps {
  player: PlayerResponse | null
  name: string
  initials: string
  sourceNameCount: number
}

/**
 * Player avatar shown in the View Profile header.
 *
 * Renders the verified photograph (square, ``object-fit: cover``) when a valid
 * Wikimedia URL exists, and the initials tile otherwise. The photo is stacked
 * over the initials tile inside a fixed-size box, so the layout never shifts
 * while the image loads or if it fails; a failed load simply stays on the
 * initials fallback (no broken-image icon).
 *
 * A compact attribution line is rendered under the avatar for photos whose
 * licence requires credit (link to the Commons file page, author, licence).
 */
function PlayerAvatar({
  player,
  name,
  initials,
  sourceNameCount,
}: PlayerAvatarProps) {
  const photoUrl = player?.photo_url ?? null
  const [loadedUrl, setLoadedUrl] = useState<string | null>(null)
  const [failedUrl, setFailedUrl] = useState<string | null>(null)

  // Load state is keyed by URL: changing player/photo naturally resets it
  // without an effect, so no stale "loaded" state carries across players.
  const canShowPhoto = isValidPhotoUrl(photoUrl) && failedUrl !== photoUrl
  const photoLoaded = canShowPhoto && loadedUrl === photoUrl
  const credit = canShowPhoto ? photoCreditFor(player) : null

  return (
    <div className="flex w-14 shrink-0 flex-col items-center">
      <div
        data-testid="player-avatar"
        className="relative flex size-14 items-center justify-center overflow-hidden rounded-md bg-forest font-heading text-caption font-semibold leading-tight text-white"
      >
        <div
          data-testid="player-avatar-fallback"
          aria-hidden="true"
          className="flex size-full flex-col items-center justify-center"
        >
          <span>{initials}</span>
          <span className="mt-0.5 text-micro font-normal text-white/70">
            {sourceNameCount > 0 ? sourceNameCount : '—'}
          </span>
        </div>
        {canShowPhoto && photoUrl && (
          <img
            src={photoUrl}
            alt={`Photograph of ${name}`}
            loading="lazy"
            decoding="async"
            data-testid="player-avatar-photo"
            data-loaded={photoLoaded ? 'true' : 'false'}
            onLoad={() => setLoadedUrl(photoUrl)}
            onError={() => setFailedUrl(photoUrl)}
            className={`absolute inset-0 size-full object-cover transition-opacity duration-150 ${photoLoaded ? 'opacity-100' : 'opacity-0'
              }`}
          />
        )}
      </div>
      {credit && (
        <p
          data-testid="player-photo-credit"
          className="mt-1 max-w-full break-words text-center text-[0.5rem] leading-tight text-muted"
        >
          {credit.sourceUrl ? (
            <a
              href={credit.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              title={`Photo: ${credit.sourceName}${credit.attribution ? ` · ${credit.attribution}` : ''}${credit.license ? ` · ${credit.license}` : ''}`}
              aria-label={`Photo credit: ${credit.sourceName}${credit.attribution ? `, ${credit.attribution}` : ''}${credit.license ? `, ${credit.license}` : ''}`}
              className="underline decoration-border-default underline-offset-2 hover:text-olive-slate"
            >
              Photo credit
            </a>
          ) : (
            'Photo credit'
          )}
        </p>
      )}
    </div>
  )
}

export default PlayerAvatar
