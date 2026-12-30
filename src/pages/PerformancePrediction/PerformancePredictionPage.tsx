import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, Beaker, Check, ChevronDown, LoaderCircle, Play } from 'lucide-react'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import PlayerPicker from '../PlayerComparison/components/PlayerPicker'
import type { ComparisonPlayerOption } from '../PlayerComparison/components/PlayerPicker'
import {
  normalizeContextPlayerId,
  resolveContextPlayer,
} from '../PlayerComparison/playerContext'
import {
  formatPredictionFormat,
  predictionFormats,
  type PredictionFormat,
  type PredictionRequest,
  type PredictionResponse,
} from './predictionTypes'
import { requestPrediction } from './predictionService'
import { buildPredictionRequest } from './predictionRequest'
import { buildShapFeatureImpacts } from './shapExplanation'
import { normalizePlayerRole, planPredictionTargets } from './playerRole'
import ShapFeatureChart from './ShapFeatureChart'

type LoadStatus = 'idle' | 'loading' | 'success' | 'error'

interface PerformancePredictionPageProps {
  /** Optional canonical player_id supplied by a contextual entry point (e.g. Player Profile → Predict). */
  initialPlayerId?: string | null
}

interface ContextPlayerState {
  key: string
  status: 'instant' | 'loading' | 'resolved' | 'invalid' | 'error'
  error?: unknown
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

function PerformancePredictionPage({
  initialPlayerId = null,
}: PerformancePredictionPageProps = {}) {
  const contextPlayerId = normalizeContextPlayerId(initialPlayerId)
  const [selectedPlayer, setSelectedPlayer] = useState<ComparisonPlayerOption | null>(null)
  const [format, setFormat] = useState<PredictionFormat>('test')
  const [matchStartDate, setMatchStartDate] = useState('')
  const [status, setStatus] = useState<LoadStatus>('idle')
  const [prediction, setPrediction] = useState<PredictionResponse | null>(null)
  const [errorMessage, setErrorMessage] = useState('')
  const [submitErrors, setSubmitErrors] = useState<string[]>([])
  const [contextPlayer, setContextPlayer] = useState<ContextPlayerState | null>(null)
  const [contextRetryToken, setContextRetryToken] = useState(0)
  const lastRequest = useRef<PredictionRequest | null>(null)

  // When the same canonical id that is already selected arrives (for example after
  // a refresh or a parent re-render), treat the current selection as already
  // resolved. This keeps the correct player shown without re-fetching and without
  // clobbering the display name with the raw id while a lookup is in flight.
  const matchedContextPlayerId =
    contextPlayerId !== null && selectedPlayer?.player_id === contextPlayerId
      ? contextPlayerId
      : null

  const contextLoading =
    contextPlayerId !== null &&
    matchedContextPlayerId === null &&
    contextPlayer?.key !== contextPlayerId

  // Resolve a contextual player id to the canonical option via the existing
  // player detail endpoint. Invalid ids (404) and lookup failures are surfaced
  // without blocking the normal prediction workflow; the user can still select a
  // player manually and nothing is submitted automatically.
  useEffect(() => {
    if (contextPlayerId === null) return undefined
    if (matchedContextPlayerId !== null) return undefined
    let cancelled = false
    resolveContextPlayer(contextPlayerId)
      .then((option) => {
        if (cancelled) return
        if (!option) {
          setContextPlayer({ key: contextPlayerId, status: 'invalid' })
          return
        }
        setContextPlayer({ key: contextPlayerId, status: 'resolved' })
        // Never overwrite a player the user has already chosen while the lookup
        // was in flight.
        setSelectedPlayer((current) => current ?? option)
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setContextPlayer({ key: contextPlayerId, status: 'error', error })
      })
    return () => {
      cancelled = true
    }
  }, [contextPlayerId, contextRetryToken, matchedContextPlayerId])

  const playerId = selectedPlayer?.player_id ?? ''
  const canSubmit = selectedPlayer !== null && status !== 'loading'
  // Role comes only from verified player metadata. Unknown/missing roles keep
  // the existing default (batting runs) and disclose that the role is unknown.
  const roleInfo = normalizePlayerRole(selectedPlayer?.playing_role)
  const targetPlan = planPredictionTargets(roleInfo)

  const handleSubmit = useCallback(
    async (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault()
      setErrorMessage('')
      setSubmitErrors([])
      setPrediction(null)
      setStatus('loading')

      const errors: string[] = []
      if (!selectedPlayer) errors.push('Select a player.')
      if (!isValidIsoDate(matchStartDate)) {
        errors.push('Enter a valid match start date (YYYY-MM-DD).')
      }

      if (errors.length > 0) {
        setSubmitErrors(errors)
        setStatus('idle')
        return
      }

      if (!selectedPlayer) return

      let request: PredictionRequest
      try {
        // The backend contract still requires all 7 fields. Innings number,
        // opposition and venue were removed from the form as they barely move
        // the prediction, so they are submitted with neutral defaults.
        request = buildPredictionRequest({
          player_id: selectedPlayer.player_id,
          format,
          match_start_date: matchStartDate,
          innings_number: 1,
          opposition_team_id: null,
          venue_id: null,
          venue_name: null,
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
    [selectedPlayer, format, matchStartDate],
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
    const impacts = buildShapFeatureImpacts(explanation.contributions)
    return (
      <section
        aria-label="Model explanation (SHAP)"
        className="surface-card min-w-0 rounded-panel p-4 sm:p-5"
      >
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-heading text-body font-semibold text-ink">Model explanation</h3>
            <p className="mt-1 text-micro text-muted">
              SHAP contributions in predicted-run units · {explanation.method}
            </p>
            {targetPlan.primary === 'wickets' && (
              <p className="mt-1 text-micro text-amber-700">
                This explanation belongs to the batting-runs model output only; there is no
                bowling explanation because no wicket model is served.
              </p>
            )}
          </div>
          <div className="flex items-stretch gap-2 text-micro">
            <div className="rounded-control bg-sand px-3 py-2 text-center">
              <p className="uppercase tracking-wide text-muted">Expected value</p>
              <p className="mt-0.5 text-caption font-bold tabular-nums text-ink">
                {explanation.expected_value.toFixed(2)} runs
              </p>
            </div>
            <div className="rounded-control bg-forest px-3 py-2 text-center">
              <p className="uppercase tracking-wide text-white/60">Predicted</p>
              <p className="mt-0.5 text-caption font-bold tabular-nums text-white">
                {prediction.predicted_runs.toFixed(2)} runs
              </p>
            </div>
          </div>
        </div>
        <ShapFeatureChart
          impacts={impacts}
          label="Grouped SHAP feature impact chart"
        />
        <p className="mt-4 border-t border-border-subtle pt-3 text-caption leading-relaxed text-muted">
          SHAP values describe how each feature moves the model&rsquo;s prediction, measured in
          predicted-run units. They are not causal effects, percentages, or guaranteed outcomes.
          Additivity residual: {explanation.additivity_residual.toExponential(2)}.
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

      <form
        onSubmit={handleSubmit}
        className="surface-card grid grid-cols-4 gap-x-4 gap-y-4 p-4 max-[680px]:grid-cols-2 max-[420px]:grid-cols-1"
      >
        {contextPlayerId !== null &&
          matchedContextPlayerId === null &&
          contextPlayer !== null &&
          contextPlayer.key === contextPlayerId &&
          contextPlayer.status !== 'resolved' && (
            <div
              role="alert"
              className="col-span-full flex flex-wrap items-center justify-between gap-3 rounded-control border border-amber-200 bg-amber-50 px-3 py-2 text-caption text-amber-800"
            >
              <span>
                {contextPlayer.status === 'invalid'
                  ? `Player "${contextPlayerId}" could not be found. Select a player manually below.`
                  : `Could not load player "${contextPlayerId}". Select a player manually below.`}
              </span>
              {contextPlayer.status === 'error' && (
                <button
                  type="button"
                  onClick={() => setContextRetryToken((token) => token + 1)}
                  className="rounded-control border border-amber-300 px-2 py-1 text-micro font-medium text-amber-900 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                >
                  Retry player lookup
                </button>
              )}
            </div>
          )}
        {submitErrors.length > 0 && (
          <div className="col-span-full rounded-control border border-red-200 bg-red-50 px-3 py-2 text-caption text-red-800 mb-3">
            <ul className="list-disc list-inside space-y-1 text-sm">
              {submitErrors.map((message, index) => (
                <li key={index}>{message}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="min-w-0">
          <PlayerPicker
            label="Player"
            player={selectedPlayer}
            excludedPlayerIds={[]}
            onSelect={setSelectedPlayer}
          />
          {contextLoading && (
            <p role="status" className="mt-1 text-[0.5625rem] text-muted">
              Loading player...
            </p>
          )}
        </div>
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
        <div className="col-span-full flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
          <p className="min-w-0 flex-1 text-caption text-muted">
            Scenario: {selectedPlayer ? selectedPlayer.displayName : 'no player selected'} ·
            {roleInfo.label} · {formatPredictionFormat(format)} · {matchStartDate || 'date not set'}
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

          <section className="surface-card min-w-0 rounded-panel p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-heading text-body font-semibold text-ink">Role context</h3>
                <p className="mt-1 text-micro text-muted">
                  Verified playing role from player metadata · {roleInfo.label}
                </p>
              </div>
              <span className="rounded-full bg-sand px-2 py-1 text-[9px] uppercase tracking-wide text-muted">
                {roleInfo.hasVerifiedRole ? 'Verified role' : 'Role unknown'}
              </span>
            </div>
            <p className="mt-3 text-caption leading-relaxed text-olive-slate">
              {targetPlan.missingWicketPrediction
                ? `${roleInfo.label} role: wickets are the primary metric for this role, but the connected backend currently exposes only a batting-runs model. No wicket estimate is fabricated or derived; any runs value shown is the only real model output.`
                : `${roleInfo.label} role: the primary prediction metric is predicted runs from the connected model.`}
            </p>
          </section>

          <section className="grid grid-cols-3 gap-3 max-sm:grid-cols-1">
            {targetPlan.primary === 'wickets' ? (
              <>
                <article className="surface-card min-w-0 px-5 py-4">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-micro font-medium text-olive-slate">Predicted Wickets</h3>
                    <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">Primary</span>
                  </div>
                  <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
                    Not available yet
                  </p>
                  <p className="mt-1 text-micro text-muted">
                    No wicket-prediction model is served by the backend for this role, so no
                    wicket estimate is fabricated.
                  </p>
                </article>
                <article className="surface-card min-w-0 px-5 py-4">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-micro font-medium text-olive-slate">Predicted Runs</h3>
                    <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-muted">Secondary</span>
                  </div>
                  <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
                    {prediction.predicted_runs.toFixed(2)} runs
                  </p>
                  <p className="mt-1 text-micro text-muted">
                    Batting output only · not a bowling estimate
                  </p>
                </article>
              </>
            ) : (
              <>
                <article className="surface-card min-w-0 px-5 py-4">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-micro font-medium text-olive-slate">Predicted Runs</h3>
                    <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">
                      {targetPlan.missingWicketPrediction ? 'Batting' : 'Model'}
                    </span>
                  </div>
                  <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
                    {prediction.predicted_runs.toFixed(2)} runs
                  </p>
                  <p className="mt-1 text-micro text-muted">
                    Generated {new Date(prediction.generated_at).toLocaleString()}
                  </p>
                </article>
                {targetPlan.secondary === 'wickets' && (
                  <article className="surface-card min-w-0 px-5 py-4">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-micro font-medium text-olive-slate">Predicted Wickets</h3>
                      <span className="rounded bg-sand px-1.5 py-0.5 text-[0.5625rem] text-bronze">Bowling</span>
                    </div>
                    <p className="mt-0.5 font-heading text-title font-bold leading-tight text-ink">
                      Not available yet
                    </p>
                    <p className="mt-1 text-micro text-muted">
                      No wicket-prediction model is served by the backend for this role, so no
                      bowling estimate is fabricated.
                    </p>
                  </article>
                )}
              </>
            )}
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

          <section className="grid grid-cols-1 gap-4">
          <div className="surface-card min-w-0 rounded-panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="font-heading text-body font-semibold text-ink">Prediction detail</h3>
                <p className="mt-1 text-micro text-muted">Model provenance and feature provenance</p>
              </div>
              <span className="rounded-full bg-sand px-2 py-1 text-[9px] uppercase tracking-wide text-muted">
                {prediction.model.model_version}
              </span>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Player</p>
                <p className="mt-1 truncate text-caption font-semibold text-ink">{prediction.player_id}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Format</p>
                <p className="mt-1 text-caption font-semibold text-ink">{formatPredictionFormat(prediction.format)}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Model</p>
                <p className="mt-1 truncate text-caption font-semibold text-ink">{prediction.model.model_type.split('.').pop()}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">History cutoff</p>
                <p className="mt-1 text-caption font-semibold text-ink">{prediction.feature_provenance.history_cutoff_exclusive}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Prior format innings</p>
                <p className="mt-1 font-heading text-caption font-bold text-ink">{prediction.feature_provenance.prior_format_innings}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Source revision</p>
                <p className="mt-1 font-heading text-caption font-bold text-ink">{prediction.feature_provenance.source_revision}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Feature schema</p>
                <p className="mt-1 truncate text-caption font-semibold text-ink">{prediction.model.feature_schema_version}</p>
              </div>
              <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2.5">
                <p className="text-[0.5625rem] uppercase tracking-wide text-muted">Prediction ID</p>
                <p className="mt-1 truncate text-caption font-mono text-ink">{prediction.prediction_id}</p>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border-subtle pt-3 text-micro text-muted">
              <span>Artifact SHA-256: <span className="font-mono text-ink">{prediction.model.artifact_sha256}</span></span>
              <span>Generated {new Date(prediction.generated_at).toLocaleString()}</span>
            </div>
          </div>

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
