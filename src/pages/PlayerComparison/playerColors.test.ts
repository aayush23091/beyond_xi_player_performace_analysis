import { describe, expect, it } from 'vitest'
import {
  PLAYER_COMPARISON_PALETTE,
  buildPlayerColorMap,
  getPlayerColor,
} from './playerColors'

describe('playerColors', () => {
  it('provides at least five visually distinct palette colours', () => {
    expect(PLAYER_COMPARISON_PALETTE.length).toBeGreaterThanOrEqual(5)
    expect(new Set(PLAYER_COMPARISON_PALETTE).size).toBe(PLAYER_COMPARISON_PALETTE.length)
  })

  it('assigns distinct colours to two, three, four and five players', () => {
    for (const count of [2, 3, 4, 5]) {
      const ids = Array.from({ length: count }, (_, index) => `p${index + 1}`)
      const map = buildPlayerColorMap(ids)
      const colours = ids.map((id) => map.get(id))
      expect(new Set(colours).size).toBe(count)
    }
  })

  it('keeps the same colour for a player id regardless of lookup order', () => {
    const map = buildPlayerColorMap(['p1', 'p2', 'p3'])
    expect(map.get('p1')).toBe(getPlayerColor(0))
    expect(map.get('p2')).toBe(getPlayerColor(1))
    expect(map.get('p3')).toBe(getPlayerColor(2))
  })

  it('wraps safely for negative or out-of-range indexes', () => {
    expect(getPlayerColor(-1)).toBe(PLAYER_COMPARISON_PALETTE[PLAYER_COMPARISON_PALETTE.length - 1])
    expect(getPlayerColor(PLAYER_COMPARISON_PALETTE.length)).toBe(PLAYER_COMPARISON_PALETTE[0])
  })

  it('does not assign duplicate colours when the same id appears twice', () => {
    const map = buildPlayerColorMap(['p1', 'p1', 'p2'])
    expect(map.size).toBe(2)
    expect(map.get('p1')).not.toBe(map.get('p2'))
  })
})
