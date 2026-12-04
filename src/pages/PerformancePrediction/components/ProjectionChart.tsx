import type { PredictionResponse } from '../predictionTypes'

interface ProjectionChartProps {
  prediction: PredictionResponse
}

const chartWidth = 480
const chartHeight = 218
const plotLeft = 38
const plotRight = 468
const plotTop = 18
const plotBottom = 174
const ticks = [0, 30, 60, 90, 120]

function ProjectionChart({ prediction }: ProjectionChartProps) {
  const values = [
    ...prediction.historicalInnings,
    prediction.projectedRuns.estimate,
    prediction.projectedRuns.estimate,
    prediction.projectedRuns.estimate,
  ]
  const labels = ['M-4', 'M-3', 'M-2', 'M-1', 'Last', 'Next+1', 'Next+2', 'Next+3']
  const points = values.map((value, index) => ({
    value,
    x: plotLeft + (index / (labels.length - 1)) * (plotRight - plotLeft),
    y: plotBottom - (value / 120) * (plotBottom - plotTop),
  }))
  const projectedPoints = [points[4], ...points.slice(5)]
  const projectedLine = projectedPoints
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
    .join(' ')
  const rangeTop = plotBottom - (prediction.projectedRuns.high / 120) * (plotBottom - plotTop)
  const rangeBottom = plotBottom - (prediction.projectedRuns.low / 120) * (plotBottom - plotTop)

  return (
    <svg
      role="img"
      aria-label="Illustrative historical innings and projected runs with an uncertainty interval"
      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
      preserveAspectRatio="none"
      className="h-full min-h-56 w-full"
    >
      {ticks.map((tick) => {
        const y = plotBottom - (tick / 120) * (plotBottom - plotTop)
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
              x={plotLeft - 8}
              y={y + 3}
              textAnchor="end"
              fill="var(--text-tertiary)"
              fontSize="11"
              fontFamily="var(--font-body)"
            >
              {tick}
            </text>
          </g>
        )
      })}
      <path
        d={`M ${points[5].x} ${rangeTop} L ${points[7].x} ${rangeTop} L ${points[7].x} ${rangeBottom} L ${points[5].x} ${rangeBottom} Z`}
        fill="var(--color-bronze)"
        fillOpacity="0.16"
      />
      <path
        d={points
          .slice(0, 5)
          .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
          .join(' ')}
        fill="none"
        stroke="var(--color-sage)"
        strokeWidth="1.5"
        vectorEffect="non-scaling-stroke"
      />
      <path
        d={projectedLine}
        fill="none"
        stroke="var(--color-bronze)"
        strokeWidth="1.5"
        strokeDasharray="4 3"
        vectorEffect="non-scaling-stroke"
      />
      {points.map((point, index) => (
        <g key={labels[index]}>
          <circle
            cx={point.x}
            cy={point.y}
            r="3.5"
            fill={index < 5 ? 'var(--color-forest)' : 'var(--color-bronze)'}
            stroke="white"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />
          <text
            x={point.x}
            y={plotBottom + 16}
            textAnchor="middle"
            fill={index < 5 ? 'var(--text-tertiary)' : '#9a6d38'}
            fontSize="11"
            fontFamily="var(--font-body)"
          >
            {labels[index]}
          </text>
        </g>
      ))}
    </svg>
  )
}

export default ProjectionChart
