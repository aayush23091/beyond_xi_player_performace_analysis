export interface LineChartPoint {
  label: string
  value: number
}

interface LineChartProps {
  data: LineChartPoint[]
  domain: [number, number]
  ticks: number[]
  formatValue: (value: number) => string
  label: string
}

const chartWidth = 680
const chartHeight = 250
const plotLeft = 52
const plotRight = 668
const plotTop = 18
const plotBottom = 210

function LineChart({ data, domain, ticks, formatValue, label }: LineChartProps) {
  const range = domain[1] - domain[0]
  const points = data.map((point, index) => ({
    ...point,
    x: plotLeft + (index / Math.max(data.length - 1, 1)) * (plotRight - plotLeft),
    y: plotBottom - ((point.value - domain[0]) / range) * (plotBottom - plotTop),
  }))
  const linePath = points
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
    .join(' ')

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
      preserveAspectRatio="none"
      className="h-full min-h-48 w-full overflow-visible"
    >
      <text
        x="12"
        y={(plotTop + plotBottom) / 2}
        textAnchor="middle"
        fill="var(--text-tertiary)"
        fontSize="10"
        fontFamily="var(--font-body)"
        transform={`rotate(-90 12 ${(plotTop + plotBottom) / 2})`}
      >
        {label.split(' trend')[0].replace(/^Illustrative (all-formats|Test|ODI|T20I) /, '')}
      </text>
      {ticks.map((tick) => {
        const y = plotBottom - ((tick - domain[0]) / range) * (plotBottom - plotTop)
        return (
          <g key={tick}>
            <line
              x1={plotLeft}
              x2={plotRight}
              y1={y}
              y2={y}
              stroke="var(--border-subtle)"
              strokeDasharray="2 4"
              vectorEffect="non-scaling-stroke"
            />
            <text
              x={plotLeft - 12}
              y={y + 3}
              textAnchor="end"
              fill="var(--text-tertiary)"
              fontSize="10"
              fontFamily="var(--font-body)"
            >
              {formatValue(tick)}
            </text>
          </g>
        )
      })}
      <line
        x1={plotLeft}
        x2={plotRight}
        y1={plotBottom}
        y2={plotBottom}
        stroke="var(--border-default)"
        vectorEffect="non-scaling-stroke"
      />
      <path
        d={linePath}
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
            fill="var(--surface-default)"
            stroke="var(--color-sage)"
            strokeWidth="1.5"
            vectorEffect="non-scaling-stroke"
          />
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

export default LineChart
