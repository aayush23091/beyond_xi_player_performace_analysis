import { useState } from 'react'
import LineChart from '../../../components/charts/LineChart'
import { getTrendData, metrics, type Discipline, type MatchFormat } from '../overviewData'
import FormatTabs from './FormatTabs'

function PerformanceTrends() {
  const [discipline, setDiscipline] = useState<Discipline>('Batting')
  const [metricIndex, setMetricIndex] = useState(0)
  const [format, setFormat] = useState<MatchFormat>('All')
  const disciplineMetrics = metrics[discipline]
  const metric = disciplineMetrics[metricIndex]
  const data = getTrendData(discipline, metricIndex, format)

  function changeDiscipline(next: Discipline) {
    setDiscipline(next)
    setMetricIndex(0)
  }

  return (
    <section aria-labelledby="performance-trends-title" className="surface-card flex min-w-0 flex-col p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="performance-trends-title" className="text-body font-medium text-ink">Performance Trends</h2>
          <p className="mt-0.5 text-micro text-muted">
            {metric.label} · Illustrative values
          </p>
        </div>
        <FormatTabs value={format} onChange={setFormat} label="Performance trend format" />
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label="Select performance discipline" className="inline-flex items-center gap-1">
          {(['Batting', 'Bowling'] as const).map((option) => {
            const active = discipline === option
            return (
              <button
                key={option}
                type="button"
                aria-pressed={active}
                onClick={() => changeDiscipline(option)}
                className={`h-7 rounded px-2 text-micro focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
                  active ? 'bg-forest text-white' : 'text-ink'
                }`}
                      style={
                        active
                          ? { backgroundColor: 'var(--color-forest)', color: 'var(--text-inverse)' }
                          : undefined
                      }
              >
                {option}
              </button>
            )
          })}
          <label className="sr-only" htmlFor="trend-metric">Performance metric</label>
          <select
            id="trend-metric"
            value={metricIndex}
            onChange={(event) => setMetricIndex(Number(event.target.value))}
            className="control ml-1 h-7 max-w-32 px-2 text-micro text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            {disciplineMetrics.map((option, index) => (
              <option key={option.label} value={index}>{option.shortLabel}</option>
            ))}
          </select>
        </div>
        <p className="flex items-center gap-1.5 text-micro text-ink">
          <span aria-hidden="true" className="h-px w-3 bg-sage" />
          Illustrative {metric.label}
        </p>
      </div>

      <div className="mt-3 min-h-52 flex-1 pl-1 pr-2">
        <LineChart
          data={data}
          domain={metric.domain}
          ticks={metric.ticks}
          formatValue={(value) => `${value}${metric.unit}`}
          label={`Illustrative ${format === 'All' ? 'all-formats' : format} ${metric.label.toLowerCase()} trend from 2019 through 2025`}
        />
      </div>
      <div className="mt-2 flex flex-wrap justify-between gap-2 border-t border-border-subtle pt-2 text-micro text-muted">
        <span>Illustrative sample values (2019–2025)</span>
        <span>{format === 'All' ? 'All Formats' : format} · {metric.label}</span>
      </div>
    </section>
  )
}

export default PerformanceTrends
