import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, Beaker, Check, ChevronDown, LoaderCircle, Play } from 'lucide-react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { getPlayerDirectory } from '../../services/players'
import {
  formatDirectoryPlayer,
  formatPredictionFormat,
  predictionFormats,
  type DirectoryPlayer,
  type PredictionFormat,
  type PredictionRequest,
  type PredictionResponse,
} from './predictionTypes'
import { requestPrediction } from './predictionService'
import { buildPredictionRequest } from './predictionRequest'

type LoadStatus = 'idle' | 'loading' | 'success' | 'error'

function formatPlayerName(player: DirectoryPlayer): string {
  return formatDirectoryPlayer(player)
}

function isValidIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false
  }
  const [year, month, day] = value.split('-').map((part) => Number(part))
  const date = new Date(year, month - 1, day)
  return (
    date.getFullYear() === year &&
    date.getMonth() === month - 1 &&
    date.getDate() === day
  )
}

function formatErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 404:
        return 'Unknown player. Check the player identifier and try again.'
      case 409:
        return 'No trained model is available for the selected format.'
      case 422:
        return `Invalid prediction context: ${String(error.detail ?? '')}`
      case 500:
        return 'Prediction inference or persistence failed. Please try again.'
      case 503:
        return 'A required prediction dependency is unavailable. Please try again.'
      default:
        return `Prediction request failed (HTTP ${error.status}). Please try again.`
    }
  }
  if (error instanceof NetworkError) {
    return 'Network error. Check your connection and try again.'
  }
  if (error instanceof TimeoutError) {
    return 'The request timed out. Please try again.'
  }
  return 'Unable to generate a prediction. Please try again.'
}

function PerformancePredictionPage() {
  const [directoryStatus, setDirectoryStatus] = useState<LoadStatus>('loading')
  const [directoryError, setDirectoryError] = useState<unknown>(null)
  const [players, setPlayers] = useState<DirectoryPlayer[]>([])
  const [playerId, setPlayerId] = useState('')
  const [format, setFormat] = useState<PredictionFormat>('test')
  const [matchStartDate, setMatchStartDate] = useState('')
  const [inningsNumber, setInningsNumber] = useState(1)
  const [opposition, setOpposition] = useState<string | null>(null)
  const [venue, setVenue] = useState<{ id: string | null; name: string | null }>({
    id: null,
    name: null,
  })
  const [status, setStatus] = useState<LoadStatus>('idle')
  const [prediction, setPrediction] = useState<PredictionResponse | null>(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [submitErrors, setSubmitErrors] = useState<string[]>([])
  const lastRequest = useRef<PredictionRequest | null>(null)

  useEffect(() => {
    let cancelled = false

    getPlayerDirectory()
      .then((response) => {
        if (cancelled) return
        setPlayers(response.items.map((item) => ({
          id: item.player_id,
          displayName: item.source_names.length > 0
            ? [...item.source_names].sort().join(' / ')
            : item.player_id,
          player_id: item.player_id,
          source_names: item.source_names,
        })))
        setDirectoryStatus('success')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setDirectoryError(error)
        setDirectoryStatus('error')
      })

    return () => {
      cancelled = true
    }
  }, [])

  const directoryLoading = directoryStatus === 'loading'
  const directoryFailed = directoryStatus === 'error'
  const canSubmit = !directoryLoading && !directoryFailed && players.length > 0 && status !== 'loading'

  function clearVenue() {
    setVenue({ id: null, name: null })
  }

  const handleSubmit = useCallback(
    async (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault()
      setErrorMessage('')
      setSubmitErrors([])
      setPrediction(null)
      setStatus('loading')

      const errors: string[] = []
      if (!playerId) errors.push('Select a player.')
      if (!isValidIsoDate(matchStartDate)) {
        errors.push('Enter a valid match start date (YYYY-MM-DD).')
      }
      if (!Number.isInteger(inningsNumber) || inningsNumber < 1) {
        errors.push('Innings number must be at least 1.')
      }

      if (errors.length > 0) {
        setSubmitErrors(errors)
        setStatus('idle')
        return
      }

      let request: PredictionRequest
      try {
        request = buildPredictionRequest({
          player_id: playerId,
          format,
          match_start_date: matchStartDate,
          innings_number: inningsNumber,
          opposition_team_id: opposition,
          venue_id: venue.id,
          venue_name: venue.name,
        })
      } catch (error) {
        setSubmitErrors([
          error instanceof Error ? error.message : 'Invalid prediction request.',
        ])
        setStatus('idle')
        return
      }

      lastRequest.current = request

      try {
        const result = await requestPrediction(request)
        setPrediction(result)
        setStatus('success')
      } catch (error) {
        setStatus('error')
        setErrorMessage(formatErrorMessage(error))
      }
    },
    [playerId, format, matchStartDate, inningsNumber, opposition, venue],
  )

  function retry() {
    if (!lastRequest.current || !canSubmit) return
    setErrorMessage('')
    setSubmitErrors([])
    setPrediction(null)
    setStatus('loading')
    void requestPrediction(lastRequest.current)
      .then((result) => {
        setPrediction(result)
        setStatus('success')
      })
      .catch((error: unknown) => {
        setStatus('error')
        setErrorMessage(formatErrorMessage(error))
      })
  }


  function shapRows() {
    if (!prediction || prediction.explanation_status !== 'available' || !prediction.explanation) {
      return null
    }
    const { explanation } = prediction
    return (
      <section aria-label="Model explanation (SHAP)" className="surface-card min-w-0 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
          <div>
            <h3 className="font-heading text-body font-semibold text-ink">Model explanation</h3>
            <p className="text-micro text-muted">
              SHAP contributions in predicted-run units
            </p>
          </div>
        </div>
        <div className="px-4 pb-4 sm:px-5">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-micro">
            <dt className="font-semibold text-ink">Expected value</dt>
            <dd className="text-right text-caption font-bold text-ink">
              {explanation.expected_value.toFixed(2)} runs
            </dd>
            <dt className="font-semibold text-ink">Predicted runs</dt>
            <dd className="text-right text-caption font-bold text-ink">
              {prediction.predicted_runs.toFixed(2)} runs
            </dd>
            <dt className="font-semibold text-ink">Method</dt>
            <dd className="text-right text-caption text-muted">{explanation.method}</dd>
            <dt className="font-semibold text-ink">Additivity residual</dt>
            <dd className="text-right text-caption text-muted">
              {explanation.additivity_residual.toExponential(2)}
            </dd>
          </dl>
        </div>
        <div className="border-t border-border-subtle">
          <table className="w-full text-left text-micro">
            <thead className="border-b border-border-subtle bg-subtle">
              <tr>
                <th scope="col" className="px-4 py-3 text-left font-semibold text-ink">Feature</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold text-ink">Feature value</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold text-ink">SHAP value</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold text-ink">Direction</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {explanation.contributions.map((contribution, index) => {
                const sign = contribution.shap_value > 0 ? 'positive' : contribution.shap_value < 0 ? 'negative' : 'neutral'
                return (
                  <tr key={`${contribution.feature}-${index}`} className="last:border-0">
                    <td className="px-4 py-3 text-caption font-medium text-ink">{contribution.feature}</td>
                    <td className="px-4 py-3 text-right text-caption text-muted">{contribution.feature_value.toFixed(2)}</td>
                    <td className={`px-4 py-3 text-right text-caption font-medium ${sign === 'positive' ? 'text-emerald-700' : sign === 'negative' ? 'text-red-700' : 'text-muted'}`}>
                      {contribution.shap_value >= 0 ? '+' : ''}{contribution.shap_value.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right text-micro text-muted">
                      {sign === 'positive' ? 'Increases prediction' : sign === 'negative' ? 'Decreases prediction' : 'No effect'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-3 border-t border-border-subtle pt-3 px-4 pb-4 sm:px-5 text-caption leading-relaxed text-muted">
          SHAP values describe how each feature moves the model&rsquo;s prediction, measured in
          predicted-run units. They are not causal effects, percentages, or guaranteed outcomes.
          Positive values increase the predicted runs; negative values decrease them.
        </p>
      </section>
    )
  }

  return (
    <div className="mx-auto max-w-[74rem] space-y-5 pb-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-[20rem]">
          <h2 className="font-heading text-display font-semibold leading-tight text-ink">
            Performance prediction.
          </h2>
          <p className="mt-1 max-w-[35rem] text-caption leading-relaxed text-olive-slate">
            Generate a machine-learning prediction of individual player performance for an
            upcoming innings, using the connected FastAPI prediction service.
          </p>
        </div>
        <div className="flex w-full max-w-[20rem] shrink-0 items-center gap-3 rounded-control bg-forest px-4 py-3 text-caption leading-snug text-white sm:w-auto">
          <Beaker aria-hidden="true" size={16} className="shrink-0 text-bronze" />
          <div className="min-w-0">
            <p className="font-medium">Pipeline: Live</p>
            <p className="mt-0.5">Model served by backend</p>
            <p className="mt-1 text-micro text-white/70">
              Real predictions from trained model artifacts via POST /api/v1/predictions
            </p>
          </div>
        </div>
      </section>

      {directoryStatus === 'loading' && (
        <p role="status" className="text-caption text-muted">Loading player directory&hellip;</p>
      )}
      {directoryFailed && (
        <p className="rounded-control border border-red-200 bg-red-50 px-3 py-2 text-caption text-red-800">
          The player directory could not be loaded. {directoryError instanceof Error ? directoryError.message : String(directoryError)}
        </p>
      )}

      <form
        onSubmit={handleSubmit}
        className="surface-card grid grid-cols-4 gap-x-4 gap-y-4 p-4 max-[680px]:grid-cols-2 max-[420px]:grid-cols-1"
      >
        {submitErrors.length > 0 && (
          <div className="col-span-full rounded-control border border-red-200 bg-red-50 px-3 py-2 text-caption text-red-800 mb-3">
            <ul className="list-disc list-inside space-y-1 text-sm">
              {submitErrors.map((message, index) => (
                <li key={index}>{message}</li>
              ))}
            </ul>
          </div>
        )}
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Player
          </span>
          <span className="relative block">
            <select
              required
              disabled={directoryLoading || directoryFailed || players.length === 0}
              value={playerId}
              onChange={(event) => setPlayerId(event.target.value)}
              className="control h-9 w-full appearance-none truncate px-2.5 pr-8 text-caption text-ink"
            >
              <option value="">Select player</option>
              {players.map((player) => (
                <option key={player.id} value={player.id}>
                  {formatPlayerName(player)}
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
              {predictionFormats.map((option) => (
                <option key={option.value} value={option.value}>
                  {formatPredictionFormat(option.value)}
                </option>
              ))}
            </select>
            <ChevronDown aria-hidden="true" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted" />
          </span>
        </label>
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Match start date
          </span>
          <span className="relative block">
            <input
              type="date"
              required
              value={matchStartDate}
              onChange={(event) => setMatchStartDate(event.target.value)}
              className="control h-9 w-full px-2.5 text-caption text-ink"
            />
          </span>
          <p className="mt-1 text-[0.5625rem] text-muted">
            Must be later than the latest ingested source match end date; the backend rejects
            earlier dates with a 422 error.
          </p>
        </label>
        <label className="min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Innings number
          </span>
          <span className="relative block">
            <input
              type="number"
              min="1"
              required
              value={inningsNumber}
              onChange={(event) => setInningsNumber(Math.max(0, Number(event.target.value) || 0))}
              className="control h-9 w-full px-2.5 text-caption text-ink"
            />
          </span>
        </label>
        <label className="col-span-full min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Opposition (optional)
          </span>
          <input
            type="text"
            value={opposition ?? ''}
            onChange={(event) => setOpposition(event.target.value)}
            className="control h-9 w-full px-2.5 text-caption text-ink"
            placeholder="Source team name, e.g. Australia"
          />
          <p className="mt-1 text-[0.5625rem] text-muted">
            Optional. Leave blank to omit opposition. Must match the source team naming
            convention if provided.
          </p>
        </label>
        <label className="col-span-full min-w-0">
          <span className="mb-1 block text-[0.625rem] font-semibold uppercase tracking-wide text-olive-slate">
            Venue (optional)
          </span>
          <span className="flex items-center gap-2">
            <select
              value={venue.id ?? ''}
              onChange={() => {
                clearVenue()
              }}
              className="control h-9 w-full px-2.5 text-caption text-ink"
            >
              <option value="">Not specified</option>
            </select>
            <button
              type="button"
              onClick={clearVenue}
              className="shrink-0 rounded-control border border-border-subtle px-2.5 text-caption font-medium text-ink transition-colors hover:bg-subtle"
            >
              Clear venue
            </button>
          </span>
          <p className="mt-1 text-[0.5625rem] text-muted">
            No verified venue data is available. Venue is submitted as null for both
            venue_id and venue_name.
          </p>
        </label>
        <div className="col-span-full flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
          <p className="min-w-0 flex-1 text-caption text-muted">
            Scenario: {formatPlayerName(players.find((item) => item.id === playerId) ?? { id: playerId, displayName: playerId, player_id: playerId, source_names: [] })} ·
            {formatPredictionFormat(format)} ·
            {opposition?.trim() ? opposition.trim() : 'opposition not specified'} ·
            {venue.id === null || venue.name === null ? 'venue not specified' : `${venue.name} (${venue.id})`}
          </p>
          <button
            type="submit"
            disabled={!canSubmit}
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
            {status === 'loading' ? 'Generating…' : status === 'success' ? 'Generated' : 'Generate Prediction'}
          </button>
        </div>
      </form>

      {status === 'error' && (
        <div className="rounded-control border border-red-200 bg-red-50 px-3 py-2 text-caption text-red-800 flex items-center gap-2">
          <span>{errorMessage}</span>
          <button
            type="button"
            onClick={retry}
            disabled={!canSubmit}
            className="text-[0.625rem] font-semibold text-forest hover:underline"
          >
            Retry
          </button>
        </div>
      )}

      {status === 'success' && prediction && (
        <>
          <p role="status" className="text-caption text-olive-slate">
            Prediction generated for {formatPredictionFormat(format)}.
          </p>

          <section className="grid grid-cols-3 gap-3 max-sm:grid-cols-1">
            <article className="surface-card min-w-0 px-5 py-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-micro font-medium text-olive-slate">Predicted Runs</h3>
                <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">Model</span>
              </div>
              <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
                {prediction.predicted_runs.toFixed(2)} runs
              </p>
              <p className="mt-1 text-micro text-muted">
                Generated {new Date(prediction.generated_at).toLocaleString()}
              </p>
            </article>
            <article className="surface-card min-w-0 px-5 py-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-micro font-medium text-olive-slate">Model type</h3>
                <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">Provenance</span>
              </div>
              <p className="mt-0.5 font-heading text-caption font-bold leading-tight text-ink truncate">
                {prediction.model.model_type}
              </p>
              <p className="mt-1 text-micro text-muted">
                v{prediction.model.model_version} &middot; schema {prediction.model.feature_schema_version}
              </p>
            </article>
            <article className="surface-card min-w-0 px-5 py-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-micro font-medium text-olive-slate">History cutoff</h3>
                <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">Exclusive</span>
              </div>
              <p className="mt-0.5 font-heading text-caption font-bold leading-tight text-ink">
                {prediction.feature_provenance.history_cutoff_exclusive}
              </p>
              <p className="mt-1 text-micro text-muted">
                {prediction.feature_provenance.prior_format_innings} prior format innings
              </p>
            </article>
          </section>

          <section className="grid grid-cols-[1.4fr_1fr] gap-4 max-md:grid-cols-1">
            <article className="surface-card min-w-0 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-heading text-body font-semibold text-ink">Prediction detail</h3>
                  <p className="text-micro text-muted">Model provenance and feature provenance</p>
                </div>
              </div>
              <dl className="mt-4 space-y-3 text-micro">
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Prediction ID</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink truncate">{prediction.prediction_id}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Player</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.player_id}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Format</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{formatPredictionFormat(prediction.format)}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Model type</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.model.model_type}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Model version</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.model.model_version}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Artifact SHA-256</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink truncate">{prediction.model.artifact_sha256}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Feature schema version</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.model.feature_schema_version}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Source revision</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.feature_provenance.source_revision}</dd>
                </div>
                <div className="border-b border-border-subtle pb-2">
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">History cutoff (exclusive)</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.feature_provenance.history_cutoff_exclusive}</dd>
                </div>
                <div>
                  <dt className="text-[0.5625rem] uppercase tracking-wide text-muted">Prior format innings</dt>
                  <dd className="mt-0.5 text-caption font-semibold text-ink">{prediction.feature_provenance.prior_format_innings}</dd>
                </div>
              </dl>
            </article>

            {shapRows()}
          </section>

          {prediction.explanation_status === 'unavailable' && (
            <section className="surface-card min-w-0 p-4">
              <div className="flex items-start justify-between gap-2 px-4 py-3 sm:px-5">
                <div>
                  <h3 className="font-heading text-body font-semibold text-ink">Model explanation</h3>
                  <p className="text-micro text-muted">SHAP explanation status from the backend</p>
                </div>
              </div>
              <div className="border border-amber-200 bg-amber-50 px-4 py-3 mt-4 sm:mt-0 sm:px-5 sm:pb-5">
                <p className="text-caption text-amber-800">
                  The model explanation could not be generated for this prediction.
                </p>
                {prediction.explanation_error_code && (
                  <p className="mt-1 text-micro text-amber-700">
                    Error code: <span className="font-semibold">{prediction.explanation_error_code}</span>
                  </p>
                )}
                <p className="mt-2 text-micro text-amber-700">
                  This does not mean the prediction failed. The predicted runs value above is still
                  valid; only the feature-attribution explanation is unavailable.
                </p>
              </div>
            </section>
          )}

          <a
            href={`?player=${playerId}&page=profile`}
            className="inline-flex items-center gap-1 pt-0.5 text-micro font-medium text-bronze hover:text-ink"
          >
            View Player Profile <ArrowRight aria-hidden="true" size={11} />
          </a>
        </>
      )}
    </div>
  )
}

export default PerformancePredictionPage
