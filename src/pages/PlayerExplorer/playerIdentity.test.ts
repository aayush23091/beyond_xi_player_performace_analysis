import { describe, expect, it } from 'vitest'

import {
  calculateAge,
  formatStatisticValue,
  getDisplayName,
  parseIsoDate,
  toDirectoryPlayer,
} from './playerIdentity'

describe('getDisplayName', () => {
  it('uses the deterministic case-insensitive lexicographically smallest alias', () => {
    expect(
      getDisplayName(['Second Spelling', 'alias example', 'Alias Example']),
    ).toBe('Alias Example')
  })

  it('uses original spelling as the tie-breaker for case-only differences', () => {
    expect(getDisplayName(['alice', 'Alice'])).toBe('Alice')
  })

  it('trims names and ignores blank entries', () => {
    expect(getDisplayName(['   ', '  Alice  ', 'Bob'])).toBe('Alice')
  })

  it('returns an empty string when no usable source names exist', () => {
    expect(getDisplayName(['', '   '])).toBe('')
  })
})

describe('parseIsoDate', () => {
  it('parses valid ISO dates as local calendar dates', () => {
    const parsed = parseIsoDate('1988-11-05')
    expect(parsed?.getFullYear()).toBe(1988)
    expect(parsed?.getMonth()).toBe(10)
    expect(parsed?.getDate()).toBe(5)
  })

  it.each([null, undefined, '', 'not-a-date', '1988-13-01', '1988-02-30', '05/11/1988'])(
    'returns null for invalid value %s',
    (value) => {
      expect(parseIsoDate(value)).toBeNull()
    },
  )
})

describe('calculateAge', () => {
  it('calculates completed years on and around the birthday', () => {
    expect(calculateAge('1988-11-05', new Date(2026, 10, 4))).toBe(37)
    expect(calculateAge('1988-11-05', new Date(2026, 10, 5))).toBe(38)
    expect(calculateAge('1988-11-05', new Date(2026, 10, 6))).toBe(38)
  })

  it('handles leap-day birthdays', () => {
    expect(calculateAge('2000-02-29', new Date(2026, 1, 28))).toBe(25)
    expect(calculateAge('2000-02-29', new Date(2026, 2, 1))).toBe(26)
  })

  it('returns null for missing, invalid or future dates', () => {
    expect(calculateAge(null)).toBeNull()
    expect(calculateAge('')).toBeNull()
    expect(calculateAge('nonsense', new Date(2026, 0, 1))).toBeNull()
    expect(calculateAge('2099-01-01', new Date(2026, 0, 1))).toBeNull()
  })
})

describe('formatStatisticValue', () => {
  it('formats integers with thousands separators and decimals to two places', () => {
    expect(formatStatisticValue(28266)).toBe('28,266')
    expect(formatStatisticValue(52.5)).toBe('52.50')
    expect(formatStatisticValue(0)).toBe('0')
  })

  it('renders missing values as an em dash', () => {
    expect(formatStatisticValue(null)).toBe('—')
  })
})

describe('toDirectoryPlayer', () => {
  it('keeps the canonical player_id and derives a display name', () => {
    const player = toDirectoryPlayer({
      player_id: 'b918fe6d',
      source_names: ['Pawan Kohli', 'Kohli, Pawan'],
    })
    expect(player).toMatchObject({
      player_id: 'b918fe6d',
      source_names: ['Pawan Kohli', 'Kohli, Pawan'],
      displayName: 'Kohli, Pawan',
      id: 'b918fe6d',
    })
    expect(player.country).toBeNull()
    expect(player.date_of_birth).toBeNull()
    expect(player.playing_role).toBeNull()
    expect(player.batting_style).toBeNull()
    expect(player.bowling_style).toBeNull()
    expect(player.rank).toBeNull()
    expect(player.age).toBeNull()
  })

  it('carries verified metadata, rank and derived age through', () => {
    const player = toDirectoryPlayer({
      player_id: 'ba607b88',
      source_names: ['V Kohli'],
      country: 'India',
      date_of_birth: '1988-11-05',
      playing_role: 'Batter',
      batting_style: 'Right-hand bat',
      bowling_style: 'Right-arm medium',
      rank: 1,
      ranking: { metric: 'runs', value: 28266 },
    })
    expect(player.country).toBe('India')
    expect(player.date_of_birth).toBe('1988-11-05')
    expect(player.playing_role).toBe('Batter')
    expect(player.batting_style).toBe('Right-hand bat')
    expect(player.bowling_style).toBe('Right-arm medium')
    expect(player.rank).toBe(1)
    expect(player.rankingMetric).toBe('runs')
    expect(player.rankingValue).toBe(28266)
    expect(player.age).toBe(calculateAge('1988-11-05'))
  })

  it('falls back to the player_id when there are no usable names', () => {
    const player = toDirectoryPlayer({ player_id: 'unknown-id', source_names: [] })
    expect(player.player_id).toBe('unknown-id')
    expect(player.displayName).toBe('unknown-id')
    expect(player.id).toBe('unknown-id')
  })
})
