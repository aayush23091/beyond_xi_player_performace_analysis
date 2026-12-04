import { useState, type FormEvent } from 'react'
import { ArrowRight, Beaker, Check, ChevronDown, LoaderCircle, Play } from 'lucide-react'
import { players } from '../PlayerExplorer/playerData'
import ProjectionChart from './components/ProjectionChart'
import { illustrativePrediction, requestPrediction } from './predictionService'
import type {
  PredictionFormat,
  PredictionRequest,
  PredictionResponse,
  VenuePitchCondition,
} from './predictionTypes'

const formats: PredictionFormat[] = ['Test', 'ODI', 'T20I']
const oppositions = ['Australia', 'England', 'India', 'New Zealand', 'Pakistan', 'South Africa']
const venueConditions: VenuePitchCondition[] = [
  'Home — Balanced',
  'Away — Pace-friendly',
  'Away — Spin-friendly',
  'Neutral — Batting-friendly',
]

const sensitivityRows = [
  { condition: 'Home — Balanced', range: '54 – 72 runs', tempo: '92.4 SR' },
  { condition: 'Away — Pace-friendly', range: '41 – 58 runs', tempo: '86.8 SR' },
  { condition: 'Away — Spin-friendly', range: '46 – 64 runs', tempo: '89.1 SR' },
  { condition: 'Neutral — Batting-friendly', range: '58 – 78 runs', tempo: '96.2 SR' },
]

function formatPlayer(playerId: string) {
  const player = players.find((candidate) => candidate.id === playerId)
  return player ? `${player.name} (${player.country} · ${player.role})` : ''
}

function PerformancePredictionPage() {
  const [playerId, setPlayerId] = useState(players[0].id)
  const [format, setFormat] = useState<PredictionFormat>('ODI')
  const [opposition, setOpposition] = useState('Australia')
  const [venuePitch, setVenuePitch] = useState<VenuePitchCondition>('Home — Balanced')
  const [prediction, setPrediction] = useState<PredictionResponse>(illustrativePrediction)
  const [status, setStatus] = useState<'idle' | 'loading' | 'success' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const request: PredictionRequest = { playerId, format, opposition, venuePitch }
    setStatus('loading')
    setErrorMessage('')

    try {
      const result = await requestPrediction(request)
      setPrediction(result)
      setStatus('success')
    } catch (error) {
      setStatus('error')
      setErrorMessage(
        error instanceof Error ? error.message : 'Unable to update the illustrative projection.',
      )
    }
  }

  return (
    <div className="mx-auto max-w-[74rem] space-y-5 pb-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-[20rem]">
          <h2 className="font-heading text-display font-semibold leading-tight text-ink">
            Performance prediction.
          </h2>
          <p className="mt-1 max-w-[35rem] text-caption leading-relaxed text-olive-slate">
            Explore machine-learning projections of individual player performance under
            specific match conditions.
          </p>
        </div>
        <div className="flex w-full max-w-[20rem] shrink-0 items-center gap-3 rounded-control bg-forest px-4 py-3 text-caption leading-snug text-white sm:w-auto">
          <Beaker aria-hidden="true" size={16} className="shrink-0 text-bronze" />
          <div className="min-w-0">
            <p className="font-medium">Pipeline: Development</p>
            <p className="mt-0.5">Model training pending</p>
            <p className="mt-1 text-micro text-white/70">
              Prototype simulation using illustrative values
            </p>
          </div>
        </div>
      </section>

      <form
        onSubmit={handleSubmit}
        className="surface-card grid grid-cols-4 gap-x-4 gap-y-4 p-4 max-[680px]:grid-cols-2 max-[420px]:grid-cols-1"
      >
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Player
          </span>
          <span className="relative block">
            <select
              required
              value={playerId}
              onChange={(event) => setPlayerId(event.target.value)}
              className="control h-9 w-full appearance-none truncate px-2.5 pr-8 text-caption text-ink"
            >
              <option value="">Select player</option>
              {players.map((player) => (
                <option key={player.id} value={player.id}>
                  {player.name} ({player.country} · {player.role})
                </option>
              ))}
            </select>
            <ChevronDown aria-hidden="true" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
          </span>
        </label>
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Format
          </span>
          <span className="relative block">
            <select
              required
              value={format}
              onChange={(event) => setFormat(event.target.value as PredictionFormat)}
              className="control h-9 w-full appearance-none px-2.5 pr-8 text-caption text-ink"
            >
              {formats.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
            <ChevronDown aria-hidden="true" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
          </span>
        </label>
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Opposition
          </span>
          <span className="relative block">
            <select
              required
              value={opposition}
              onChange={(event) => setOpposition(event.target.value)}
              className="control h-9 w-full appearance-none px-2.5 pr-8 text-caption text-ink"
            >
              {oppositions.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
            <ChevronDown aria-hidden="true" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
          </span>
        </label>
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Venue &amp; pitch
          </span>
          <span className="relative block">
            <select
              required
              value={venuePitch}
              onChange={(event) => setVenuePitch(event.target.value as VenuePitchCondition)}
              className="control h-9 w-full appearance-none px-2.5 pr-8 text-caption text-ink"
            >
              {venueConditions.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
            <ChevronDown aria-hidden="true" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
          </span>
        </label>
        <div className="col-span-full flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
          <p className="min-w-0 flex-1 text-caption text-muted">
            Scenario: {formatPlayer(playerId)} · {format} vs {opposition} · {venuePitch}
            <span className="text-bronze"> (illustrative simulation)</span>
          </p>
          <button
            type="submit"
            disabled={status === 'loading'}
            style={{ color: 'var(--text-inverse)' }}
            className="flex h-8 shrink-0 items-center gap-2 rounded-control bg-forest px-3 text-caption font-medium text-white transition-colors hover:bg-olive-slate disabled:cursor-wait disabled:opacity-70"
          >
            {status === 'loading' ? (
              <LoaderCircle aria-hidden="true" size={13} className="animate-spin" />
            ) : status === 'success' ? (
              <Check aria-hidden="true" size={13} />
            ) : (
              <Play aria-hidden="true" size={13} />
            )}
            {status === 'loading' ? 'Updating…' : 'Update Illustrative Projection'}
          </button>
        </div>
      </form>

      {status === 'success' && (
        <p role="status" className="text-caption text-olive-slate">
          Illustrative projection updated. No trained prediction model is connected.
        </p>
      )}
      {status === 'error' && (
        <p role="alert" className="rounded-control border border-red-200 bg-red-50 px-3 py-2 text-caption text-red-800">
          {errorMessage}
        </p>
      )}

      <section aria-label="Illustrative prediction results" className="grid grid-cols-3 gap-3 max-sm:grid-cols-1">
        <article className="surface-card min-w-0 px-5 py-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-micro font-medium text-olive-slate">Projected Next Innings</h3>
            <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">Illustrative</span>
          </div>
          <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
            {prediction.projectedRuns.low} – {prediction.projectedRuns.high} runs
          </p>
          <p className="mt-1 text-micro text-muted">
            Point estimate: {prediction.projectedRuns.estimate} runs (prototype)
          </p>
        </article>
        <article className="surface-card min-w-0 px-5 py-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-micro font-medium text-olive-slate">Projected Strike Rate</h3>
            <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">Illustrative</span>
          </div>
          <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
            {prediction.projectedStrikeRate.toFixed(1)}
          </p>
          <p className="mt-1 text-micro text-muted">Runs per 100 balls expected</p>
        </article>
        <article className="surface-card min-w-0 px-5 py-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-micro font-medium text-olive-slate">Uncertainty Band</h3>
            <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">Pending training</span>
          </div>
          <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
            ± {prediction.uncertainty.margin.toFixed(1)}
          </p>
          <p className="mt-1 text-micro text-muted">
            Illustrative {prediction.uncertainty.intervalPercent}% interval · not calibrated
          </p>
        </article>
      </section>

      <section className="grid grid-cols-[1.4fr_1fr] gap-4 max-md:grid-cols-1">
        <article className="surface-card min-w-0 p-4">
          <h3 className="font-heading text-body font-semibold text-ink">Trajectory &amp; projection band</h3>
          <p className="text-micro text-muted">Recent historical innings vs. projected next 3 innings (illustrative)</p>
          <div className="mt-1 flex items-center gap-3 text-[0.5625rem] text-olive-slate" aria-label="Chart legend">
            <span className="flex items-center gap-1"><span className="h-px w-3 bg-sage" />Historical</span>
            <span className="flex items-center gap-1"><span className="h-px w-3 bg-bronze" />Projected</span>
          </div>
          <div className="mt-2">
            <ProjectionChart prediction={prediction} />
          </div>
          <p className="mt-1 border-t border-border-subtle pt-2 text-micro text-olive-slate">
            Shaded region indicates illustrative {prediction.uncertainty.intervalPercent}% prediction interval
          </p>
        </article>

        <article className="surface-card min-w-0 p-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="font-heading text-body font-semibold text-ink">Feature drivers</h3>
              <p className="text-micro text-muted">Planned model input weights (illustrative)</p>
            </div>
            <span className="mt-0.5 shrink-0 text-[0.5625rem] text-olive-slate">Prototype weights</span>
          </div>
          <div className="mt-4 space-y-3">
            {prediction.featureDrivers.map((driver) => (
              <div key={driver.label}>
                <div className="mb-1.5 flex justify-between gap-2 text-caption">
                  <span className="font-medium text-ink">{driver.label}</span>
                  <span className="text-olive-slate">{driver.weight}%</span>
                </div>
                <div
                  role="img"
                  aria-label={`${driver.label}: illustrative ${driver.weight}%`}
                  className="h-2 overflow-hidden rounded-full bg-sand"
                >
                  <div
                    className="h-full rounded-full bg-sage"
                    style={{ width: `${driver.weight}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
          <p className="mt-4 border-t border-border-subtle pt-3 text-caption leading-relaxed text-muted">
            These are illustrative placeholders, not SHAP explanations or outputs from a trained model.
          </p>
        </article>
      </section>

      <section className="surface-card min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
          <div>
            <h3 className="font-heading text-body font-semibold text-ink">Condition sensitivity</h3>
            <p className="text-micro text-muted">Illustrative projection variance across venue &amp; pitch profiles</p>
          </div>
          <a
            href={`?player=${playerId}&page=profile`}
            className="inline-flex items-center gap-1 pt-0.5 text-micro font-medium text-bronze hover:text-ink"
          >
            View Player Profile <ArrowRight aria-hidden="true" size={11} />
          </a>
        </div>
        <div className="hidden overflow-x-auto sm:block">
          <table className="w-full min-w-[35rem] border-collapse text-left text-micro">
            <thead className="border-y border-border-subtle bg-subtle text-olive-slate">
              <tr>
                <th scope="col" className="px-5 py-3 font-medium">Venue / Pitch Condition</th>
                <th scope="col" className="px-5 py-3 text-right font-medium">Projected Range</th>
                <th scope="col" className="px-5 py-3 text-right font-medium">Expected Tempo</th>
                <th scope="col" className="px-5 py-3 text-right font-medium">Model Status</th>
              </tr>
            </thead>
            <tbody>
              {sensitivityRows.map((row) => (
                <tr key={row.condition} className="border-b border-border-subtle last:border-0">
                  <th scope="row" className="px-5 py-3 text-left font-semibold text-ink">{row.condition}</th>
                  <td className="whitespace-nowrap px-5 py-3 text-right font-heading text-caption font-bold text-ink">{row.range}</td>
                  <td className="whitespace-nowrap px-5 py-3 text-right text-olive-slate">{row.tempo}</td>
                  <td className="whitespace-nowrap px-5 py-3 text-right">
                    <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">Illustrative</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="divide-y divide-border-subtle px-4 sm:hidden">
          {sensitivityRows.map((row) => (
            <li key={row.condition} className="py-3.5 first:pt-0 last:pb-4">
              <div className="flex items-start justify-between gap-2">
                <h4 className="text-caption font-semibold text-ink">{row.condition}</h4>
                <span className="shrink-0 rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">
                  Illustrative
                </span>
              </div>
              <dl className="mt-2 grid grid-cols-2 gap-3">
                <div>
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Range</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{row.range}</dd>
                </div>
                <div>
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Tempo</dt>
                  <dd className="mt-0.5 text-caption text-olive-slate">{row.tempo}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ul>
      </section>

      {prediction.modelStatus === 'training-pending' && (
        <p className="sr-only">Model training pending. This page currently displays illustrative demo values.</p>
      )}
    </div>
  )
}

export default PerformancePredictionPage
