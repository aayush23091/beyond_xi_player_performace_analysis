/**
 * Reusable player-to-colour mapping for the Player Comparison page.
 *
 * One palette and one mapping function are shared by every comparison
 * visualisation (radar chart, bar chart, legends and player labels) so a
 * player's colour stays identical across all of them and no two active
 * players ever share a colour.
 *
 * The palette has five visually distinct hues chosen for legibility on the
 * light dashboard registers while remaining clearly separable from one
 * another. Colour is never the only identifier: each chart also carries
 * player names/labels and the legend shows the player's name next to the
 * colour swatch.
 */
export const PLAYER_COMPARISON_PALETTE = [
  '#B88A52', // Player 1 — bronze primary
  '#3B7FB5', // Player 2 — blue
  '#3F8F7A', // Player 3 — teal/green
  '#8B6AB3', // Player 4 — purple
  '#D1783C', // Player 5 — orange
] as const

/**
 * Resolve the colour for a player based on their position in the ordered
 * selected players list. Positions are stable for a given selection order,
 * so a player keeps the same colour across every chart, legend and label.
 */
export function getPlayerColor(index: number): string {
  const normalized = ((index % PLAYER_COMPARISON_PALETTE.length) + PLAYER_COMPARISON_PALETTE.length) %
    PLAYER_COMPARISON_PALETTE.length
  return PLAYER_COMPARISON_PALETTE[normalized]
}

/**
 * Build a lookup of canonical player_id -> colour for the active selection.
 * Active players are assumed unique, which guarantees distinct colours for
 * selections of up to five players.
 */
export function buildPlayerColorMap(playerIds: readonly string[]): Map<string, string> {
  const map = new Map<string, string>()
  playerIds.forEach((playerId, index) => {
    if (!map.has(playerId)) {
      map.set(playerId, getPlayerColor(index))
    }
  })
  return map
}
