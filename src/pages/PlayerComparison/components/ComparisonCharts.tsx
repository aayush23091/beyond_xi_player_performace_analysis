import type { PlayerComparisonEntry, PlayerFormat } from '../../../types/api'
import { buildPlayerColorMap } from '../playerColors'

type MetricView = 'Batting Metrics' | 'Bowling Metrics' | 'Fielding Metrics'

interface ComparisonChartsProps {
  players: PlayerComparisonEntry[]
  format: PlayerFormat
  metricView: MetricView
}

function valueHandle(metricView: MetricView): {
  label: string
  value: (player: PlayerComparisonEntry) => number | null
  decimals: number
} {
  if (metricView === 'Batting Metrics') {
    return {
      label: 'Batting average',
      value: (player) => player.batting.average,
      decimals: 1,
    }
  }
  if (metricView === 'Bowling Metrics') {
    return {
      label: 'Bowling economy rate',
      value: (player) => player.bowling.economy,
      decimals: 1,
    }
  }
  return {
    label: 'Fielding catches',
    value: (player) => player.fielding.catches,
    decimals: 0,
  }
}

function RadarChart({
  players,
  metricView,
  colorMap,
}: {
  players: PlayerComparisonEntry[]
  metricView: MetricView
  colorMap: Map<string, string>
}) {
  const isBatting = metricView === 'Batting Metrics'
  const isBowling = metricView === 'Bowling Metrics'
  const labels = isBatting
    ? ['Runs', 'Average', 'Strike Rate', 'Hundreds', 'Matches']
    : isBowling
      ? ['Wickets', 'Bowling Avg', 'Economy', 'Balls', 'Matches']
      : ['Catches', 'Run Outs', 'Stumpings']
  const rawValues = players.map((player) =>
    isBatting
      ? [
        player.batting.runs,
        player.batting.average,
        player.batting.strike_rate,
        player.batting.hundreds,
        player.batting.matches,
      ]
      : isBowling
        ? [
          player.bowling.wickets,
          player.bowling.average,
          player.bowling.economy,
          player.bowling.balls_bowled,
          player.bowling.matches,
        ]
        : [player.fielding.catches, player.fielding.run_outs, player.fielding.stumpings],
  )
  const maxima = labels.map((_, index) =>
    Math.max(1, ...rawValues.map((values) => values[index] ?? 0)),
  )
  const data = rawValues.map((values) =>
    values.map((value, index) =>
      value === null ? null : Math.max(0, Math.min(1, value / maxima[index])),
    ),
  )
  const center = 120
  const radius = 84
  const positions = labels.map((_, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / labels.length
    return { x: center + Math.cos(angle) * radius, y: center + Math.sin(angle) * radius }
  })
  const polygon = (values: (number | null)[]) =>
    values
      .map((value, index) => {
        const angle = -Math.PI / 2 + (index * 2 * Math.PI) / labels.length
        const scale = value ?? 0
        return `${center + Math.cos(angle) * radius * scale},${center + Math.sin(angle) * radius * scale}`
      })
      .join(' ')

  return (
    <svg role="img" aria-label={`${metricView} radar chart`} viewBox="0 0 240 240" className="h-full w-full">
      {[0.25, 0.5, 0.75, 1].map((scale) => (
        <polygon
          key={scale}
          points={polygon(labels.map(() => scale))}
          fill="none"
          stroke="var(--border-subtle)"
          strokeWidth="1"
        />
      ))}
      {positions.map((point, index) => (
        <g key={labels[index]}>
          <line x1={center} y1={center} x2={point.x} y2={point.y} stroke="var(--border-subtle)" />
          <text
            x={center + (point.x - center) * 1.24}
            y={center + (point.y - center) * 1.24 + 3}
            textAnchor="middle"
            fill="var(--text-secondary)"
            fontSize="11"
            fontFamily="var(--font-body)"
          >
            {labels[index]}
          </text>
        </g>
      ))}
      {data.map((values, index) => {
        const color = colorMap.get(players[index].player_id) ?? '#78897b'
        return values.every((value) => value !== null) ? (
          <polygon
            key={players[index].player_id}
            points={polygon(values)}
            fill={color}
            fillOpacity="0.18"
            stroke={color}
            strokeWidth="1.5"
          />
        ) : null
      })}
    </svg>
  )
}

function FormatBarChart({
  players,
  metricView,
  format,
  colorMap,
}: {
  players: PlayerComparisonEntry[]
  metricView: MetricView
  format: PlayerFormat
  colorMap: Map<string, string>
}) {
  const { label, value, decimals } = valueHandle(metricView)
  const values = players.map(value)
  const maxValue = Math.max(1, ...values.filter((item): item is number => item !== null))

  return (
    <svg role="img" aria-label={`${label} for ${formatLabel(metricView)} (${format})`} viewBox="0 0 480 210" className="h-full w-full">
      {[0, 0.5, 1].map((tick) => {
        const y = 164 - tick * 124
        return (
          <g key={tick}>
            <line x1="44" y1={y} x2="470" y2={y} stroke="var(--border-subtle)" />
            <text x="36" y={y + 4} textAnchor="end" fill="var(--text-tertiary)" fontSize="11">
              {(maxValue * tick).toFixed(0)}
            </text>
          </g>
        )
      })}
      {players.map((player, index) => {
        const item = value(player)
        const height = item === null ? 0 : (item / maxValue) * 124
        const groupX = 76 + index * (360 / Math.max(players.length, 1))
        const color = colorMap.get(player.player_id) ?? '#78897b'
        return (
          <g key={player.player_id}>
            {item !== null && (
              <>
                <rect
                  x={groupX}
                  y={164 - height}
                  width="28"
                  height={height}
                  rx="2"
                  fill={color}
                />
                <text
                  x={groupX + 14}
                  y={158 - height}
                  textAnchor="middle"
                  fill="var(--text-secondary)"
                  fontSize="10"
                >
                  {item.toFixed(decimals)}
                </text>
              </>
            )}
            <text
              x={groupX + 14}
              y="190"
              textAnchor="middle"
              fill="var(--text-secondary)"
              fontSize="10"
            >
              {(player.name ?? player.player_id).split(' ').slice(-1)[0]}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

function formatLabel(metricView: MetricView): string {
  return metricView.replace(' Metrics', '').toLowerCase()
}

function Legend({
  players,
  colorMap,
}: {
  players: PlayerComparisonEntry[]
  colorMap: Map<string, string>
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-muted">
      {players.map((player) => (
        <span key={player.player_id} className="inline-flex items-center gap-1">
          <span
            className="size-1.5 rounded-full"
            style={{ backgroundColor: colorMap.get(player.player_id) ?? '#78897b' }}
          />
          {player.name ?? player.player_id}
        </span>
      ))}
    </div>
  )
}

function ComparisonCharts({ players, format, metricView }: ComparisonChartsProps) {
  const { label } = valueHandle(metricView)
  // One mapping for every chart, legend and label on this render.
  const colorMap = buildPlayerColorMap(players.map((player) => player.player_id))
  return (
    <>
      <div className="grid min-w-0 grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="surface-card flex min-h-[26rem] min-w-0 flex-col p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="font-heading text-body font-medium text-ink">Attribute radar</h3>
              <p className="text-caption text-muted">{metricView} · normalized comparison</p>
            </div>
            <Legend players={players} colorMap={colorMap} />
          </div>
          <div className="mx-auto mt-3 h-64 w-full max-w-96">
            <RadarChart players={players} metricView={metricView} colorMap={colorMap} />
          </div>
          <p className="mt-auto border-t border-border-subtle pt-3 text-caption text-muted">
            Normalized within each metric using the selected comparison values. Incomplete profiles are omitted.
          </p>
        </section>

        <section className="surface-card flex min-h-[26rem] min-w-0 flex-col p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="font-heading text-body font-medium text-ink">Selected format comparison</h3>
              <p className="text-caption text-muted">{label} · {format === 'all' ? 'All formats' : format.toUpperCase()}</p>
            </div>
            <Legend players={players} colorMap={colorMap} />
          </div>
          <div className="mt-4 h-64 w-full">
            <FormatBarChart players={players} metricView={metricView} format={format} colorMap={colorMap} />
          </div>
          <p className="mt-auto border-t border-border-subtle pt-3 text-caption text-muted">
            Values are copied from the comparison API for the selected format; missing values remain blank.
          </p>
        </section>
      </div>
    </>
  )
}

export default ComparisonCharts
