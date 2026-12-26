export interface InsightBar {
  label: string
  value: number | null
  display: string
}

/* ------------------------------------------------------------------ */
/* Shared helpers                                                      */
/* ------------------------------------------------------------------ */

const bodyFont = 'var(--font-body)'
const headingFont = 'var(--font-heading)'
const ink = 'var(--text-primary)'
const secondary = 'var(--text-secondary)'
const tertiary = 'var(--text-tertiary)'

function EmptyChart({
  label,
  width,
  height,
  message = 'No data available',
}: {
  label: string
  width: number
  height: number
  message?: string
}) {
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${width} ${height}`}
      className="h-full min-h-24 w-full"
    >
      <text
        x={width / 2}
        y={height / 2 + 4}
        textAnchor="middle"
        fill={tertiary}
        fontSize="11"
        fontFamily={bodyFont}
      >
        {message}
      </text>
    </svg>
  )
}

/* ------------------------------------------------------------------ */
/* Ranked horizontal bar chart — used for runs by opposition           */
/* ------------------------------------------------------------------ */

interface HorizontalBarChartProps {
  data: InsightBar[]
  label: string
  unit?: string
  showValues?: boolean
}

const barHeight = 30
const barGap = 12
const rankWidth = 22
const labelWidth = 118
const topPad = 8
const hbarWidth = 620
// The end label always sits in its own right-hand gutter so a full-length bar
// can never collide with the value text.
const valueGutter = 150

/**
 * Ranked horizontal bar chart for metrics that share one unit (runs by
 * opposition). Null values are shown as a dash and never plotted as zero.
 */
export function HorizontalBarChart({
  data,
  label,
  unit,
  showValues = true,
}: HorizontalBarChartProps) {
  const valid = data.filter(
    (item): item is InsightBar & { value: number } =>
      item.value != null && item.value >= 0,
  )
  const max = Math.max(1, ...valid.map((item) => item.value))
  const height = topPad * 2 + data.length * (barHeight + barGap)
  const trackX = rankWidth + labelWidth
  const trackWidth = hbarWidth - trackX - valueGutter
  const total = valid.reduce((sum, item) => sum + item.value, 0)

  if (valid.length === 0) {
    return <EmptyChart label={label} width={hbarWidth} height={70} />
  }

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${hbarWidth} ${height}`}
      className="h-full min-h-40 w-full"
    >
      <defs>
        <linearGradient id="bx-hbar-fill" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="var(--color-forest)" />
          <stop offset="100%" stopColor="var(--color-sage)" />
        </linearGradient>
      </defs>
      {data.map((item, index) => {
        const y = topPad + index * (barHeight + barGap)
        const hasValue = item.value != null && item.value >= 0
        const barWidth = hasValue
          ? Math.max(4, ((item.value as number) / max) * trackWidth)
          : 0
        const share =
          hasValue && total > 0
            ? Math.round(((item.value as number) / total) * 100)
            : null
        const barEnd = trackX + barWidth
        const labelX = Math.min(barEnd + 10, hbarWidth - 4 - 96)
        return (
          <g key={item.label}>
            <text
              x={rankWidth - 8}
              y={y + barHeight / 2 + 4}
              textAnchor="end"
              fill={tertiary}
              fontSize="10"
              fontFamily={headingFont}
              fontWeight="600"
            >
              {index + 1}
            </text>
            <text
              x={trackX - 10}
              y={y + barHeight / 2 + 4}
              textAnchor="end"
              fill={secondary}
              fontSize="11"
              fontFamily={bodyFont}
            >
              {item.label}
            </text>
            <rect
              x={trackX}
              y={y + barHeight / 2 - 2}
              width={trackWidth}
              height="4"
              rx="2"
              fill="var(--color-subtle)"
            />
            {hasValue && (
              <rect
                x={trackX}
                y={y + barHeight / 2 - 4}
                width={barWidth}
                height="8"
                rx="4"
                fill="url(#bx-hbar-fill)"
              />
            )}
            {hasValue && (
              <circle
                cx={trackX + barWidth}
                cy={y + barHeight / 2}
                r="4.5"
                fill="var(--color-forest)"
                stroke="var(--color-white)"
                strokeWidth="1.5"
              />
            )}
            {showValues ? (
              <text
                x={labelX}
                y={y + barHeight / 2 + 4}
                textAnchor="start"
                fill={hasValue ? ink : tertiary}
                fontSize="11"
                fontFamily={bodyFont}
                fontWeight="500"
              >
                {hasValue
                  ? `${item.display}${unit ? ` ${unit}` : ''}${
                      share != null ? ` · ${share}%` : ''
                    }`
                  : '—'}
              </text>
            ) : null}
          </g>
        )
      })}
    </svg>
  )
}

/* ------------------------------------------------------------------ */
/* Donut / ring chart — composition of a single total                  */
/* ------------------------------------------------------------------ */

export interface DonutSegment {
  label: string
  value: number | null
  display: string
  color: string
}

interface DonutChartProps {
  segments: DonutSegment[]
  label: string
  centerValue: string
  centerLabel: string
}

const donutSize = 200
const donutCenter = donutSize / 2
const donutRadius = 68
const donutStroke = 22
const donutCircumference = 2 * Math.PI * donutRadius

/**
 * Ring chart for parts of one whole (e.g. batting innings by milestone,
 * fielding dismissals by type). Segments with a null or non-positive value
 * are left out of the ring and listed with a dash in the legend rather than
 * being drawn as zero.
 */
export function DonutChart({
  segments,
  label,
  centerValue,
  centerLabel,
}: DonutChartProps) {
  const valid = segments.filter(
    (segment): segment is DonutSegment & { value: number } =>
      segment.value != null && segment.value > 0,
  )
  const total = valid.reduce((sum, segment) => sum + segment.value, 0)

  if (total <= 0) {
    return <EmptyChart label={label} width={donutSize} height={donutSize} />
  }

  const arcs = valid.map((segment, index) => {
    const fraction = segment.value / total
    const dash = fraction * donutCircumference
    const priorDashes = valid
      .slice(0, index)
      .reduce((sum, item) => sum + (item.value / total) * donutCircumference, 0)
    return {
      ...segment,
      dash,
      gap: donutCircumference - dash,
      offset: priorDashes,
      percent: Math.round(fraction * 100),
    }
  })

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${donutSize} ${donutSize}`}
      className="h-full w-full"
    >
      <circle
        cx={donutCenter}
        cy={donutCenter}
        r={donutRadius}
        fill="none"
        stroke="var(--color-subtle)"
        strokeWidth={donutStroke}
      />
      {arcs.map((arc) => (
        <circle
          key={arc.label}
          cx={donutCenter}
          cy={donutCenter}
          r={donutRadius}
          fill="none"
          stroke={arc.color}
          strokeWidth={donutStroke}
          strokeDasharray={`${arc.dash} ${arc.gap}`}
          strokeDashoffset={-arc.offset}
          strokeLinecap="butt"
          transform={`rotate(-90 ${donutCenter} ${donutCenter})`}
        />
      ))}
      <text
        x={donutCenter}
        y={donutCenter - 2}
        textAnchor="middle"
        fill={ink}
        fontSize="20"
        fontFamily={headingFont}
        fontWeight="600"
      >
        {centerValue}
      </text>
      <text
        x={donutCenter}
        y={donutCenter + 16}
        textAnchor="middle"
        fill={tertiary}
        fontSize="9.5"
        fontFamily={bodyFont}
      >
        {centerLabel}
      </text>
    </svg>
  )
}

/** Legend that pairs with a DonutChart. */
export function DonutLegend({
  segments,
  unitLabel,
}: {
  segments: DonutSegment[]
  unitLabel?: string
}) {
  const total = segments.reduce(
    (sum, segment) => sum + (segment.value != null && segment.value > 0 ? segment.value : 0),
    0,
  )
  return (
    <ul className="space-y-1.5 text-caption">
      {segments.map((segment) => {
        const valid = segment.value != null && segment.value > 0
        const percent = valid && total > 0 ? Math.round((segment.value! / total) * 100) : null
        return (
          <li key={segment.label} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-1.5 text-olive-slate">
              <span
                aria-hidden="true"
                className="size-2 shrink-0 rounded-full"
                style={{ backgroundColor: segment.color }}
              />
              <span>{segment.label}</span>
            </span>
            <span className="shrink-0 tabular-nums text-ink">
              {valid ? segment.display : '—'}
              {percent != null ? (
                <span className="ml-1.5 text-micro text-muted">{percent}%</span>
              ) : null}
              {unitLabel && valid ? (
                <span className="ml-1 text-micro text-muted">{unitLabel}</span>
              ) : null}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

/* ------------------------------------------------------------------ */
/* Vertical column chart — counts of one kind (batting milestones)     */
/* ------------------------------------------------------------------ */

export interface ColumnDatum {
  label: string
  value: number | null
  display: string
  color?: string
}

interface ColumnChartProps {
  data: ColumnDatum[]
  label: string
}

const colWidth = 300
const colHeight = 190
const colLeft = 16
const colRight = 284
const colTop = 24
const colBottom = 148

/**
 * Vertical column chart for a small set of same-unit counts (e.g. hundreds,
 * fifties and under-50 innings). Null values are omitted and labelled as a
 * dash rather than drawn as a zero-height column.
 */
export function ColumnChart({ data, label }: ColumnChartProps) {
  const valid = data.filter(
    (item): item is ColumnDatum & { value: number } =>
      item.value != null && item.value >= 0,
  )
  if (valid.length === 0) {
    return <EmptyChart label={label} width={colWidth} height={colHeight} />
  }
  const max = Math.max(1, ...valid.map((item) => item.value))
  const slot = (colRight - colLeft) / Math.max(data.length, 1)
  const barWidth = Math.min(44, slot * 0.5)

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${colWidth} ${colHeight}`}
      className="h-full w-full"
    >
      {[0, 0.5, 1].map((tick) => {
        const y = colBottom - tick * (colBottom - colTop)
        return (
          <g key={tick}>
            <line
              x1={colLeft}
              x2={colRight}
              y1={y}
              y2={y}
              stroke="var(--border-subtle)"
              strokeDasharray={tick === 0 ? undefined : '3 3'}
            />
            <text
              x={colRight}
              y={y - 4}
              textAnchor="end"
              fill={tertiary}
              fontSize="9"
              fontFamily={bodyFont}
            >
              {Math.round(max * tick).toLocaleString('en-US')}
            </text>
          </g>
        )
      })}
      {data.map((item, index) => {
        const hasValue = item.value != null && item.value >= 0
        const value = hasValue ? (item.value as number) : 0
        const height = (value / max) * (colBottom - colTop)
        const x = colLeft + slot * index + (slot - barWidth) / 2
        return (
          <g key={item.label}>
            <rect
              x={x}
              y={colTop}
              width={barWidth}
              height={colBottom - colTop}
              rx="5"
              fill="var(--color-subtle)"
              opacity="0.5"
            />
            {hasValue && (
              <rect
                x={x}
                y={colBottom - height}
                width={barWidth}
                height={Math.max(2, height)}
                rx="5"
                fill={item.color ?? 'var(--color-sage)'}
              />
            )}
            <text
              x={x + barWidth / 2}
              y={hasValue ? colBottom - height - 7 : colBottom - 8}
              textAnchor="middle"
              fill={hasValue ? ink : tertiary}
              fontSize="11"
              fontFamily={headingFont}
              fontWeight="600"
            >
              {hasValue ? item.display : '—'}
            </text>
            <text
              x={x + barWidth / 2}
              y={colBottom + 20}
              textAnchor="middle"
              fill={secondary}
              fontSize="10"
              fontFamily={bodyFont}
            >
              {item.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

/* ------------------------------------------------------------------ */
/* Lollipop chart — same-unit counts on a shared axis (bowling)        */
/* ------------------------------------------------------------------ */

interface LollipopChartProps {
  data: InsightBar[]
  label: string
}

const lolliWidth = 300
const lolliRow = 40
const lolliTop = 12
const lolliLabelWidth = 92
const lolliRightPad = 54

/**
 * Horizontal lollipop chart for bowling counts that share one unit (innings,
 * wickets, maidens). Missing values are shown as a dash, never zero.
 */
export function LollipopChart({ data, label }: LollipopChartProps) {
  const valid = data.filter(
    (item): item is InsightBar & { value: number } =>
      item.value != null && item.value >= 0,
  )
  const height = lolliTop * 2 + data.length * lolliRow
  const trackX = lolliLabelWidth
  const trackWidth = lolliWidth - lolliLabelWidth - lolliRightPad
  const max = Math.max(1, ...valid.map((item) => item.value))

  if (valid.length === 0) {
    return <EmptyChart label={label} width={lolliWidth} height={70} />
  }

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${lolliWidth} ${height}`}
      className="h-full w-full"
    >
      <line
        x1={trackX}
        x2={trackX + trackWidth}
        y1={lolliTop + (data.length - 1) * lolliRow + lolliRow / 2}
        y2={lolliTop + (data.length - 1) * lolliRow + lolliRow / 2}
        stroke="var(--border-subtle)"
      />
      {data.map((item, index) => {
        const cy = lolliTop + index * lolliRow + lolliRow / 2
        const hasValue = item.value != null && item.value >= 0
        const x = hasValue ? trackX + ((item.value as number) / max) * trackWidth : trackX
        return (
          <g key={item.label}>
            <text
              x={trackX - 10}
              y={cy + 4}
              textAnchor="end"
              fill={secondary}
              fontSize="10.5"
              fontFamily={bodyFont}
            >
              {item.label}
            </text>
            <line
              x1={trackX}
              x2={hasValue ? x : trackX}
              y1={cy}
              y2={cy}
              stroke="var(--color-sage)"
              strokeWidth="2"
              opacity={hasValue ? 0.7 : 0}
            />
            {hasValue && (
              <circle
                cx={x}
                cy={cy}
                r="6"
                fill="var(--color-forest)"
                stroke="var(--color-white)"
                strokeWidth="2"
              />
            )}
            <text
              x={lolliWidth - 4}
              y={cy + 4}
              textAnchor="end"
              fill={hasValue ? ink : tertiary}
              fontSize="11"
              fontFamily={bodyFont}
              fontWeight="500"
            >
              {hasValue ? item.display : '—'}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
