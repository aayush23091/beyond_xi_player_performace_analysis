import type { ProfileMetric } from '../profileData'
import type { FormatStatistics } from '../profileData'

interface PlayerTrendChartProps {
  data: FormatStatistics['trend']
  metric: ProfileMetric
  label: string
}

const chartWidth = 680
const chartHeight = 208
const plotLeft = 54
const plotRight = 664
const plotTop = 18
const plotBottom = 169

function PlayerTrendChart({ data, metric, label }: PlayerTrendChartProps) {
  const valueFor = (point: FormatStatistics['trend'][number]) => point[metric === 'Average' ? 'average' : metric === 'Strike Rate' ? 'strikeRate' : 'runs']
  const values = data.map(valueFor)
  const min = metric === 'Runs' ? 0 : Math.floor(Math.min(...values) / 10) * 10
  const max = Math.ceil(Math.max(...values) / 10) * 10 || 10
  const range = Math.max(max - min, 1)
  const ticks = Array.from({ length: 5 }, (_, index) => min + (range * index) / 4)
  const points = data.map((point, index) => ({
    ...point,
    value: valueFor(point),
    x: plotLeft + (index / Math.max(data.length - 1, 1)) * (plotRight - plotLeft),
    y: plotBottom - ((valueFor(point) - min) / range) * (plotBottom - plotTop),
  }))
  const path = points
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
    .join(' ')

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
      preserveAspectRatio="none"
      className="h-full min-h-56 w-full"
    >
      {ticks.map((tick) => {
        const y = plotBottom - ((tick - min) / range) * (plotBottom - plotTop)
        return (
          <g key={tick}>
            <line
              x1={plotLeft}
              x2={plotRight}
              y1={y}
              y2={y}
              stroke="var(--border-subtle)"
              vectorEffect="non-scaling-stroke"
            />
            <text
              x={plotLeft - 11}
              y={y + 3}
              textAnchor="end"
              fill="var(--text-tertiary)"
              fontSize="10"
              fontFamily="var(--font-body)"
            >
              {Math.round(tick)}
            </text>
          </g>
        )
      })}
      <path
        d={path}
        fill="none"
        stroke="var(--color-sage)"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
      {points.map((point) => (
        <g key={point.label}>
          <circle
            cx={point.x}
            cy={point.y}
            r="3.5"
            fill="var(--color-forest)"
            vectorEffect="non-scaling-stroke"
          />
          <text
            x={point.x}
            y={point.y - 8}
            textAnchor="middle"
            fill="var(--text-primary)"
            fontSize="9"
            fontFamily="var(--font-body)"
          >
            {Math.round(point.value * 10) / 10}
          </text>
          <text
            x={point.x}
            y={plotBottom + 18}
            textAnchor="middle"
            fill="var(--text-tertiary)"
            fontSize="10"
            fontFamily="var(--font-body)"
          >
            {point.label}
          </text>
        </g>
      ))}
    </svg>
  )
}

export default PlayerTrendChart
