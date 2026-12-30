import { describe, expect, it } from 'vitest'
import { toComparisonPlayerOption } from './playerContext'
import type { PlayerResponse } from '../../types/api'

const basePlayer: PlayerResponse = {
  player_id: 'ba607b88',
  source_names: ['V Kohli'],
}

describe('toComparisonPlayerOption', () => {
  it('preserves the verified playing_role from the player API payload', () => {
    const option = toComparisonPlayerOption({
      ...basePlayer,
      player_id: 'd12143bf',
      source_names: ['JM Anderson'],
      playing_role: 'Bowler',
    })

    expect(option).toEqual({
      player_id: 'd12143bf',
      displayName: 'JM Anderson',
      source_names: ['JM Anderson'],
      playing_role: 'Bowler',
    })
  })

  it('maps a missing playing_role to null rather than inventing a role', () => {
    const option = toComparisonPlayerOption({ ...basePlayer })
    expect(option.playing_role).toBeNull()
  })
})
