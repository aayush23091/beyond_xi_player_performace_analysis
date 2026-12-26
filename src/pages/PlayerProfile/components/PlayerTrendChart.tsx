import type { TrendPoint } from '../profileData'
import type { BowlingTrendPoint, BattingMetric, BowlingMetric } from '../profileData'

const chartWidth = 680
const chartHeight = 208
const plotLeft = 54
const plotRight = 664
const plotTop = 18
const plotBottom = 169

interface ChartSeries {
  data: { label: string; value: number | null }[]
  metricLabel: string
  formatValue: (value: number) => string
  color: string
  zeroBaseline: boolean
}

interface PlayerTrendChartProps {
  variant: 'batting'
  data: TrendPoint[]
  metric: BattingMetric
  label: string
}

interface BowlingTrendChartProps {
  variant: 'bowling'
  data: BowlingTrendPoint[]
  metric: BowlingMetric
  label: string
}

type CombinedChartProps = PlayerTrendChartProps | BowlingTrendChartProps

function buildSeries(variant: 'batting', data: TrendPoint[], metric: BattingMetric): ChartSeries
function buildSeries(variant: 'bowling', data: BowlingTrendPoint[], metric: BowlingMetric): ChartSeries
function buildSeries(
  variant: 'batting' | 'bowling',
  data: TrendPoint[] | BowlingTrendPoint[],
  metric: BattingMetric | BowlingMetric,
): ChartSeries {
  if (variant === 'bowling') {
    const points = data as BowlingTrendPoint[]
    if (metric === 'Economy') {
      return {
        data: points.map((point) => ({ label: point.label, value: point.economy })),
        metricLabel: 'Economy (runs per over)',
        formatValue: (value) => value.toFixed(2),
        color: 'var(--color-sage)',
        zeroBaseline: false,
      }
    }
    if (metric === 'Average') {
      return {
        data: points.map((point) => ({ label: point.label, value: point.average })),
        metricLabel: 'Bowling Average (runs / wicket)',
        formatValue: (value) => value.toFixed(1),
        color: 'var(--color-sage)',
        zeroBaseline: false,
      }
    }
    return {
      data: points.map((point) => ({ label: point.label, value: point.wickets })),
      metricLabel: 'Wickets taken',
      formatValue: (value) => String(Math.round(value)),
      color: 'var(--color-sage)',
      zeroBaseline: true,
    }
  }

  const points = data as TrendPoint[]
  if (metric === 'Strike Rate') {
    return {
      data: points.map((point) => ({ label: point.label, value: point.strikeRate })),
      metricLabel: 'Batting Strike Rate (runs / 100 balls)',
      formatValue: (value) => value.toFixed(1),
      color: 'var(--color-sage)',
      zeroBaseline: false,
    }
  }
  if (metric === 'Runs') {
    return {
      data: points.map((point) => ({ label: point.label, value: point.runs })),
      metricLabel: 'Runs scored',
      formatValue: (value) => String(Math.round(value)),
      color: 'var(--color-sage)',
      zeroBaseline: true,
    }
  }
  return {
    data: points.map((point) => ({ label: point.label, value: point.average })),
    metricLabel: 'Batting Average (runs / dismissal)',
    formatValue: (value) => value.toFixed(1),
    color: 'var(--color-sage)',
    zeroBaseline: false,
  }
}

function PlayerTrendChart(props: CombinedChartProps) {
  const series =
    props.variant === 'bowling'
      ? buildSeries('bowling', props.data, props.metric)
      : buildSeries('batting', props.data, props.metric)

  const validPoints = series.data.filter(
    (point): point is { label: string; value: number } => point.value != null,
  )

  if (validPoints.length === 0) {
    return (
      <svg
        role="img"
        aria-label={props.label}
        viewBox={`0 0 ${chartWidth} ${chartHeight}`}
        preserveAspectRatio="none"
        className="h-full min-h-56 w-full"
      >
        <text
          x={chartWidth / 2}
          y={chartHeight / 2}
          textAnchor="middle"
          fill="var(--text-tertiary)"
          fontSize="12"
          fontFamily="var(--font-body)"
        >
          No data available
        </text>
      </svg>
    )
  }

  const values = validPoints.map((point) => point.value)
  const min = series.zeroBaseline
    ? 0
    : Math.floor(Math.min(...values) / 10) * 10
  const max = Math.ceil(Math.max(...values) / 10) * 10 || 10
  const range = Math.max(max - min, 1)
  const ticks = Array.from({ length: 5 }, (_, index) => min + (range * index) / 4)
  const points = validPoints.map((point, index) => ({
    ...point,
    x: plotLeft + (index / Math.max(validPoints.length - 1, 1)) * (plotRight - plotLeft),
    y: plotBottom - ((point.value - min) / range) * (plotBottom - plotTop),
  }))
  const path = points
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
    .join(' ')

  return (
    <svg
      role="img"
      aria-label={props.label}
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
        stroke={series.color}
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
            {series.formatValue(point.value)}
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
