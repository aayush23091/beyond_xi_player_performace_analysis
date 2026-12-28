import type { ShapFeatureImpact } from './shapExplanation'

const chartWidth = 620
const rowHeight = 34
const topPad = 10
const labelWidth = 176
const valueGutter = 62
const axisX = labelWidth
const trackRight = chartWidth - valueGutter
const halfTrack = (trackRight - axisX) / 2

interface ShapFeatureChartProps {
  impacts: ShapFeatureImpact[]
  label: string
}

/**
 * Diverging horizontal bar chart of grouped SHAP feature contributions.
 *
 * Positive contributions extend right of the zero axis (emerald), negative
 * contributions extend left (terracotta). Each row is annotated with its
 * signed contribution in predicted-run units, and the largest driver is
 * called out in a one-line caption.
 */
function ShapFeatureChart({ impacts, label }: ShapFeatureChartProps) {
  if (impacts.length === 0) {
    return (
      <div className="flex min-h-32 items-center justify-center rounded-control border border-dashed border-border-default text-caption text-muted">
        No feature contributions were returned for this prediction.
      </div>
    )
  }

  const maxAbs = Math.max(1e-9, ...impacts.map((impact) => Math.abs(impact.shapValue)))
  const barScale = (value: number) => (Math.abs(value) / maxAbs) * halfTrack
  const height = topPad * 2 + impacts.length * rowHeight
  const topDriver = impacts[0]

  return (
    <div className="space-y-3">
      <svg
        role="img"
        aria-label={label}
        viewBox={`0 0 ${chartWidth} ${height}`}
        className="w-full"
        preserveAspectRatio="xMidYMid meet"
      >
        <line
          x1={axisX + halfTrack}
          x2={axisX + halfTrack}
          y1={topPad - 2}
          y2={height - topPad + 2}
          stroke="var(--border-default)"
        />
        {impacts.map((impact, index) => {
          const y = topPad + index * rowHeight
          const positive = impact.shapValue >= 0
          const magnitude = barScale(impact.shapValue)
          const barX = positive ? axisX + halfTrack : axisX + halfTrack - magnitude
          const barWidth = Math.max(2, magnitude)
          const valueX = positive ? barX + barWidth + 8 : barX - 8
          const valueAnchor = positive ? 'start' : 'end'

          return (
            <g key={impact.key}>
              <text
                x={axisX - 12}
                y={y + rowHeight / 2 + 4}
                textAnchor="end"
                fill="var(--text-secondary)"
                fontSize="11"
                fontFamily="var(--font-body)"
              >
                {impact.label}
              </text>
              <rect
                x={barX}
                y={y + rowHeight / 2 - 6}
                width={barWidth}
                height="12"
                rx="6"
                fill={positive ? 'var(--color-sage)' : 'var(--color-bronze)'}
                opacity="0.92"
              />
              <text
                x={valueX}
                y={y + rowHeight / 2 + 4}
                textAnchor={valueAnchor}
                fill="var(--text-primary)"
                fontSize="11"
                fontWeight="600"
                fontFamily="var(--font-body)"
              >
                {impact.shapValue >= 0 ? '+' : '−'}
                {Math.abs(impact.shapValue).toFixed(2)}
              </text>
            </g>
          )
        })}
      </svg>
      <div className="flex flex-wrap items-center justify-between gap-2 text-micro text-muted">
        <span className="inline-flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="size-2.5 rounded-full"
              style={{ backgroundColor: 'var(--color-sage)' }}
            />
            Raises prediction
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="size-2.5 rounded-full"
              style={{ backgroundColor: 'var(--color-bronze)' }}
            />
            Lowers prediction
          </span>
        </span>
        {topDriver && (
          <span className="tabular-nums">
            Largest driver: {topDriver.label} ({topDriver.shapValue >= 0 ? '+' : '−'}
            {Math.abs(topDriver.shapValue).toFixed(2)} runs)
          </span>
        )}
      </div>
    </div>
  )
}

export default ShapFeatureChart
