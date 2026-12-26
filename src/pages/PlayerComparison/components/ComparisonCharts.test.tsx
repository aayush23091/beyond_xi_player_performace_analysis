import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { PlayerComparisonEntry } from '../../../types/api'
import ComparisonCharts from './ComparisonCharts'
import { PLAYER_COMPARISON_PALETTE } from '../playerColors'

function entry(player_id: string, name: string | null, overrides: Partial<PlayerComparisonEntry> = {}): PlayerComparisonEntry {
  return {
    player_id,
    name,
    batting: {
      matches: 10,
      innings: 10,
      runs: 500,
      outs: 8,
      average: 62.5,
      balls_faced: 600,
      strike_rate: 83.3,
      highest_score: 100,
      hundreds: 1,
      fifties: 2,
      fours: 40,
      sixes: 5,
    },
    bowling: {
      matches: 10,
      innings: 4,
      balls_bowled: 120,
      runs_conceded: 100,
      wickets: 5,
      average: 20,
      economy: 5,
      strike_rate: 24,
    },
    fielding: { catches: 3, run_outs: 1, stumpings: 0 },
    completeness: {
      batting_runs_complete: true,
      batting_balls_faced_complete: true,
      batting_boundaries_complete: true,
      bowling_legal_balls_complete: true,
      bowling_runs_conceded_complete: true,
      bowling_wickets_complete: true,
    },
    ...overrides,
  }
}

function renderCharts(players: PlayerComparisonEntry[]) {
  return render(
    <ComparisonCharts players={players} format="all" metricView="Batting Metrics" />,
  )
}

function distinctFillColors(container: HTMLElement): string[] {
  const values = Array.from(container.querySelectorAll('[fill]'))
    .map((node) => node.getAttribute('fill') ?? '')
    .filter((value) => value && !value.startsWith('var(') && value !== 'none')
  return Array.from(new Set(values))
}

describe('ComparisonCharts colours', () => {
  it('assigns distinct colours for two selected players', () => {
    const { container } = renderCharts([entry('p1', 'Player One'), entry('p2', 'Player Two')])
    const colors = distinctFillColors(container)
    expect(colors).toEqual(expect.arrayContaining([PLAYER_COMPARISON_PALETTE[0], PLAYER_COMPARISON_PALETTE[1]]))
    expect(new Set([PLAYER_COMPARISON_PALETTE[0], PLAYER_COMPARISON_PALETTE[1]]).size).toBe(2)
  })

  it('assigns distinct colours for three, four and five selected players', () => {
    for (const count of [3, 4, 5]) {
      const players = Array.from({ length: count }, (_, index) =>
        entry(`p${index + 1}`, `Player ${index + 1}`),
      )
      const { container, unmount } = renderCharts(players)
      const colors = distinctFillColors(container)
      const expected = PLAYER_COMPARISON_PALETTE.slice(0, count)
      expected.forEach((color) => expect(colors).toContain(color))
      unmount()
    }
  })

  it('uses the same colour for a player across radar, bar chart and legends', () => {
    const { container } = renderCharts([entry('p1', 'Player One'), entry('p2', 'Player Two')])
    const firstColor = PLAYER_COMPARISON_PALETTE[0]

    // Radar polygon stroke + fill, bar rect fill, legend swatch background, and player card swatch are all derived from the same map.
    const radarPolygon = container.querySelector('svg[aria-label*="radar chart"] polygon[fill="' + firstColor + '"]')
    const barRect = container.querySelector('svg[aria-label*="Batting average"] rect[fill="' + firstColor + '"]')
    const legendSwatches = Array.from(container.querySelectorAll('span.rounded-full'))
      .map((node) => (node as HTMLElement).style.backgroundColor)
      .filter(Boolean)
    expect(radarPolygon).not.toBeNull()
    expect(barRect).not.toBeNull()
    expect(legendSwatches.some((value) => value === 'rgb(184, 138, 82)' || value === firstColor)).toBe(true)
  })

  it('updates charts and legends when a player is removed', () => {
    const { container, rerender } = renderCharts([
      entry('p1', 'Player One'),
      entry('p2', 'Player Two'),
      entry('p3', 'Player Three'),
    ])
    expect(container.textContent).toContain('Player Three')

    rerender(
      <ComparisonCharts
        players={[entry('p1', 'Player One'), entry('p2', 'Player Two')]}
        format="all"
        metricView="Batting Metrics"
      />,
    )
    expect(container.textContent).not.toContain('Player Three')
    const barRects = Array.from(container.querySelectorAll('svg[aria-label*="Batting average"] rect'))
    expect(barRects).toHaveLength(2)
    const fills = barRects.map((node) => node.getAttribute('fill'))
    expect(fills).toEqual([PLAYER_COMPARISON_PALETTE[0], PLAYER_COMPARISON_PALETTE[1]])
  })

  it('updates charts and legends when a player is added', () => {
    const { container, rerender } = renderCharts([entry('p1', 'Player One'), entry('p2', 'Player Two')])
    rerender(
      <ComparisonCharts
        players={[entry('p1', 'Player One'), entry('p2', 'Player Two'), entry('p3', 'Player Three')]}
        format="all"
        metricView="Batting Metrics"
      />,
    )
    const barRects = Array.from(container.querySelectorAll('svg[aria-label*="Batting average"] rect'))
    expect(barRects).toHaveLength(3)
    expect(barRects.map((node) => node.getAttribute('fill'))).toEqual([
      PLAYER_COMPARISON_PALETTE[0],
      PLAYER_COMPARISON_PALETTE[1],
      PLAYER_COMPARISON_PALETTE[2],
    ])
    expect(container.textContent).toContain('Player Three')
  })

  it('keeps player names visible in legends so colour is not the only identifier', () => {
    renderCharts([entry('p1', 'Player One'), entry('p2', 'Player Two')])
    // Each legend is rendered for radar and bar charts.
    expect(screen.getAllByText('Player One').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Player Two').length).toBeGreaterThanOrEqual(2)
  })

  it('does not plot null metrics as invented zeros', () => {
    const withNull = entry('p1', 'Player One', {
      batting: { ...entry('p1', null).batting, average: null },
    })
    const withValue = entry('p2', 'Player Two')
    const { container } = renderCharts([withNull, withValue])
    const barRects = Array.from(container.querySelectorAll('svg[aria-label*="Batting average"] rect'))
    // Only the player with a real value renders a bar; the null player is left blank.
    expect(barRects).toHaveLength(1)
    expect(barRects[0].getAttribute('fill')).toBe(PLAYER_COMPARISON_PALETTE[1])
  })
})
