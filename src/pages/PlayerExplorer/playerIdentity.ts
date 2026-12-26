import type { PlayerDirectoryItem, PlayerResponse } from '../../types/api'

export interface DirectoryPlayer extends PlayerResponse {
  displayName: string
  id: string
  rank?: number | null
  rankingMetric?: string | null
  rankingValue?: number | null
  age?: number | null
}

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/

/**
 * Parse an ISO ``YYYY-MM-DD`` date as a local calendar date.
 *
 * Returns ``null`` for empty or invalid values so the UI can show ``—``
 * rather than an invalid date or a negative age.
 */
export function parseIsoDate(value: string | null | undefined): Date | null {
  if (!value) {
    return null
  }
  const match = ISO_DATE_RE.exec(value.trim())
  if (!match) {
    return null
  }
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const date = new Date(year, month - 1, day)
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null
  }
  return date
}

/**
 * Completed years of age on ``today``; ``null`` when the date of birth is
 * missing, invalid, or in the future. Age is never stored — it is always
 * derived from the verified date of birth.
 */
export function calculateAge(
  dateOfBirth: string | null | undefined,
  today: Date = new Date(),
): number | null {
  const born = parseIsoDate(dateOfBirth)
  if (!born) {
    return null
  }
  const reference = new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate(),
  )
  if (born.getTime() > reference.getTime()) {
    return null
  }
  let age = reference.getFullYear() - born.getFullYear()
  const birthdayPassed =
    reference.getMonth() > born.getMonth() ||
    (reference.getMonth() === born.getMonth() &&
      reference.getDate() >= born.getDate())
  if (!birthdayPassed) {
    age -= 1
  }
  return Math.max(age, 0)
}

export function getDisplayName(sourceNames: readonly string[]): string {
  const names = sourceNames
    .map((name) => name.trim())
    .filter((name) => name.length > 0)

  if (names.length === 0) {
    return ''
  }

  return [...names].sort((left, right) => {
    const leftKey = left.toLocaleLowerCase()
    const rightKey = right.toLocaleLowerCase()

    if (leftKey === rightKey) {
      return left < right ? -1 : left > right ? 1 : 0
    }

    return leftKey < rightKey ? -1 : 1
  })[0]
}

export function toDirectoryPlayer(
  player: PlayerDirectoryItem | PlayerResponse,
): DirectoryPlayer {
  const item = player as PlayerDirectoryItem
  const ranking = item.ranking ?? null
  return {
    ...player,
    country: player.country ?? null,
    date_of_birth: player.date_of_birth ?? null,
    playing_role: player.playing_role ?? null,
    batting_style: player.batting_style ?? null,
    bowling_style: player.bowling_style ?? null,
    id: player.player_id,
    displayName: getDisplayName(player.source_names) || player.player_id,
    rank: typeof item.rank === 'number' ? item.rank : null,
    rankingMetric: ranking?.metric ?? null,
    rankingValue: ranking?.value ?? null,
    age: calculateAge(player.date_of_birth),
  }
}

export function formatStatisticValue(value: number | null): string {
  if (value == null) {
    return '—'
  }
  return Number.isInteger(value) ? value.toLocaleString('en-US') : value.toFixed(2)
}
