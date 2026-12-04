import type { Player } from '../../PlayerExplorer/playerData'
import { getFormatStatistics, type ProfileFormat } from '../../PlayerProfile/profileData'

type MetricView = 'Batting Metrics' | 'Bowling Metrics'

interface ComparisonChartsProps {
  players: [Player, Player]
  format: ProfileFormat
  metricView: MetricView
}

const formatOptions = ['Test', 'ODI', 'T20I'] as const
const colors = ['var(--color-sage)', 'var(--color-bronze)'] as const

function hasFormat(player: Player, format: ProfileFormat) {
  return format === 'Overall Career' || player.formats.includes(format)
}

function getFormatValue(player: Player, format: (typeof formatOptions)[number], view: MetricView) {
  if (!player.formats.includes(format)) return null
  const stats = getFormatStatistics(player, format)
  if (view === 'Batting Metrics') {
    return player.battingAverage === null ? null : stats.average
  }
  return player.economy === null ? null : stats.economy
}

function RadarChart({
  players,
  metricView,
}: {
  players: [Player, Player]
  metricView: MetricView
}) {
  const isBatting = metricView === 'Batting Metrics'
  const labels = isBatting
    ? ['Runs', 'Average', 'Strike Rate', 'Centuries', 'Matches']
    : ['Wickets', 'Bowling Avg ↓', 'Economy ↓', 'Matches']
  const data = players.map((player) => {
    const values = isBatting
      ? [
          player.runs,
          player.battingAverage,
          player.strikeRate,
          getFormatStatistics(player, 'Overall Career').centuries,
          player.matches,
        ]
      : [player.wickets, player.bowlingAverage, player.economy, player.matches]
    const maxima = isBatting ? [30000, 70, 150, 100, 600] : [500, 60, 12, 600]
    return values.map((value, index) => {
      if (value === null) return null
      const normalized = Math.min(1, value / maxima[index])
      return !isBatting && (index === 1 || index === 2) ? 1 - normalized : normalized
    })
  })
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
    <svg role="img" aria-label={`Illustrative ${isBatting ? 'batting' : 'bowling'} attributes radar chart`} viewBox="0 0 240 240" className="h-full w-full">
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
      {data.map((values, index) => (
        values.every((value) => value !== null) && (
          <polygon
            key={players[index].id}
            points={polygon(values)}
            fill={colors[index]}
            fillOpacity="0.18"
            stroke={colors[index]}
            strokeWidth="1.5"
          />
        )
      ))}
    </svg>
  )
}

function FormatBarChart({
  players,
  metricView,
}: {
  players: [Player, Player]
  metricView: MetricView
}) {
  const values = formatOptions.map((format) => players.map((player) => getFormatValue(player, format, metricView)))
  const maxValue = Math.max(1, ...values.flatMap((pair) => pair.filter((value): value is number => value !== null)))
  const label = metricView === 'Batting Metrics' ? 'Batting average' : 'Economy rate'

  return (
    <svg
      role="img"
      aria-label={`${label} by format, illustrative data`}
      viewBox="0 0 480 210"
      className="h-full w-full"
    >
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
      {formatOptions.map((format, formatIndex) => {
        const groupX = 98 + formatIndex * 132
        return (
          <g key={format}>
            {values[formatIndex].map((value, playerIndex) => {
              const height = value === null ? 0 : (value / maxValue) * 124
              return (
                <g key={players[playerIndex].id}>
                  {value !== null && (
                    <>
                      <rect
                        x={groupX + playerIndex * 25}
                        y={164 - height}
                        width="24"
                        height={height}
                        rx="2"
                        fill={colors[playerIndex]}
                      />
                      <text
                        x={groupX + playerIndex * 32 + 12}
                        y={158 - height}
                        textAnchor="middle"
                        fill="var(--text-secondary)"
                        fontSize="10"
                      >
                        {value.toFixed(1)}
                      </text>
                    </>
                  )}
                </g>
              )
            })}
            <text
              x={groupX + 28}
              y="190"
              textAnchor="middle"
              fill="var(--text-secondary)"
              fontSize="11"
            >
              {format}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

function TrajectoryChart({
  players,
  format,
  metricView,
}: {
  players: [Player, Player]
  format: ProfileFormat
  metricView: MetricView
}) {
  const labels = ['2020', '2021', '2022', '2023', '2024']
  const profiles = players.map((player) => {
    if (!hasFormat(player, format)) return labels.map(() => null)
    const stats = format === 'Overall Career' ? null : getFormatStatistics(player, format)
    const value =
      metricView === 'Batting Metrics'
        ? player.battingAverage === null
          ? null
          : stats?.average ?? player.battingAverage
        : player.economy === null
          ? null
          : stats?.economy ?? player.economy
    const trend =
      metricView === 'Batting Metrics'
        ? [0.83, 0.91, 1, 1.12, 0.98]
        : [1.12, 1.04, 1, 0.93, 0.98]
    return labels.map((_, index) => (value === null ? null : value * trend[index]))
  })
  const maximum = Math.max(10, ...profiles.flatMap((values) => values.filter((value) => value !== null)))
  const chartTop = 20
  const chartBottom = 164
  const chartLeft = 48
  const chartRight = 520
  const x = (index: number) => chartLeft + (index / (labels.length - 1)) * (chartRight - chartLeft)
  const y = (value: number) => chartBottom - (value / maximum) * (chartBottom - chartTop)

  return (
    <svg
      role="img"
      aria-label={`Illustrative five-year ${metricView === 'Batting Metrics' ? 'batting average' : 'bowling economy'} trajectory`}
      viewBox="0 0 540 210"
      className="h-full w-full"
    >
      {[0, 0.5, 1].map((tick) => {
        const tickY = chartBottom - tick * (chartBottom - chartTop)
        return (
          <g key={tick}>
            <line x1={chartLeft} x2={chartRight} y1={tickY} y2={tickY} stroke="var(--border-subtle)" />
            <text x="38" y={tickY + 4} textAnchor="end" fill="var(--text-tertiary)" fontSize="11">
              {(maximum * tick).toFixed(0)}
            </text>
          </g>
        )
      })}
      {profiles.map((values, playerIndex) => (
        <g key={players[playerIndex].id}>
          {values.map((value, index) => (
            <g key={labels[index]}>
              {value !== null && index < values.length - 1 && values[index + 1] !== null && (
                <line
                  x1={x(index)}
                  y1={y(value)}
                  x2={x(index + 1)}
                  y2={y(values[index + 1] ?? 0)}
                  stroke={colors[playerIndex]}
                  strokeWidth="2"
                />
              )}
              {value !== null && (
                <circle cx={x(index)} cy={y(value)} r="4" fill={colors[playerIndex]} />
              )}
            </g>
          ))}
        </g>
      ))}
      {labels.map((year, index) => (
        <text
          key={year}
          x={x(index)}
          y="190"
          textAnchor="middle"
          fill="var(--text-tertiary)"
          fontSize="11"
        >
          {year}
        </text>
      ))}
    </svg>
  )
}

function Legend({ players }: { players: [Player, Player] }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-muted">
      {players.map((player, index) => (
        <span key={player.id} className="inline-flex items-center gap-1">
          <span className="size-1.5 rounded-full" style={{ backgroundColor: colors[index] }} />
          {player.name}
        </span>
      ))}
    </div>
  )
}

function ComparisonCharts({ players, format, metricView }: ComparisonChartsProps) {
  return (
    <>
      <div className="grid min-w-0 grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="surface-card flex min-h-[26rem] min-w-0 flex-col p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="font-heading text-body font-medium text-ink">Attribute radar</h3>
              <p className="text-caption text-muted">
                {metricView === 'Batting Metrics' ? 'Normalized batting profile' : 'Normalized bowling profile'} · illustrative
              </p>
            </div>
            <Legend players={players} />
          </div>
          <div className="mx-auto mt-3 h-64 w-full max-w-96">
            <RadarChart players={players} metricView={metricView} />
          </div>
          <p className="mt-auto border-t border-border-subtle pt-3 text-caption text-muted">
            Normalized against the illustrative comparison scale. Incomplete profiles are omitted.
          </p>
        </section>

        <section className="surface-card flex min-h-[26rem] min-w-0 flex-col p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="font-heading text-body font-medium text-ink">Format comparison</h3>
              <p className="text-caption text-muted">
                {metricView === 'Batting Metrics'
                  ? 'Batting average (runs / dismissal)'
                  : 'Economy rate (runs / over)'}{' '}
                by format · illustrative
              </p>
            </div>
            <Legend players={players} />
          </div>
          <div className="mt-4 h-64 w-full">
            <FormatBarChart players={players} metricView={metricView} />
          </div>
          <p className="mt-auto border-t border-border-subtle pt-3 text-caption text-muted">
            Missing format records are left blank.
          </p>
        </section>
      </div>

      <section className="surface-card flex min-h-64 min-w-0 flex-col p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="font-heading text-body font-medium text-ink">5-year performance trajectory</h3>
            <p className="text-caption text-muted">
              Annual {metricView === 'Batting Metrics' ? 'batting average (runs / dismissal)' : 'bowling economy (runs / over)'} comparison (2020–2024) · illustrative sample values
            </p>
          </div>
          <Legend players={players} />
        </div>
        <div className="mx-auto mt-4 h-56 w-full max-w-[52rem]">
          <TrajectoryChart players={players} format={format} metricView={metricView} />
        </div>
      </section>
    </>
  )
}

export default ComparisonCharts
