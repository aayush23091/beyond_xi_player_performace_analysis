import { useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import { getOverview } from '../../../services/overview'
import type { OverviewResponse } from '../../../types/api'
import type { ComparisonPlayerOption } from './PlayerPicker'

interface PlayerRecommendationsProps {
  selectedPlayerIds: string[]
  maxPlayers: number
  onAddPlayer: (player: ComparisonPlayerOption) => void
}

type LoadStatus = 'loading' | 'success' | 'error'

interface RecommendationItem {
  player_id: string
  name: string
  value: number
  metricLabel: string
}

function formatMetric(value: number): string {
  return new Intl.NumberFormat('en', { maximumFractionDigits: 1 }).format(value)
}

function toRecommendation(
  player_id: string,
  name: string | null,
  value: number,
): RecommendationItem | null {
  // Never show a recommendation without a valid canonical player ID.
  if (!player_id) return null
  return {
    player_id,
    name: name && name.trim().length > 0 ? name : player_id,
    value,
    metricLabel: '',
  }
}

/**
 * Recommendation area shown alongside the pickers. Recommendations come from
 * the real `GET /api/v1/overview` response, which exposes *overall career*
 * rankings (`top_scorers`, `top_wicket_takers`). They are never recalculated
 * from partial frontend data and never re-labelled as format-specific.
 */
function PlayerRecommendations({
  selectedPlayerIds,
  maxPlayers,
  onAddPlayer,
}: PlayerRecommendationsProps) {
  const [status, setStatus] = useState<LoadStatus>('loading')
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [retryToken, setRetryToken] = useState(0)

  useEffect(() => {
    let cancelled = false
    getOverview()
      .then((response) => {
        if (cancelled) return
        setOverview(response)
        setStatus('success')
      })
      .catch(() => {
        if (cancelled) return
        setOverview(null)
        setStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [retryToken])

  const scorers: RecommendationItem[] = (overview?.top_scorers ?? [])
    .map((entry) => {
      const base = toRecommendation(entry.player_id, entry.name, entry.runs)
      return base ? { ...base, metricLabel: 'Runs' } : null
    })
    .filter((item): item is RecommendationItem => item !== null)

  const wicketTakers: RecommendationItem[] = (overview?.top_wicket_takers ?? [])
    .map((entry) => {
      const base = toRecommendation(entry.player_id, entry.name, entry.wickets)
      return base ? { ...base, metricLabel: 'Wickets' } : null
    })
    .filter((item): item is RecommendationItem => item !== null)

  const limitReached = selectedPlayerIds.length >= maxPlayers

  function renderGroup(
    heading: string,
    items: RecommendationItem[],
    emptyLabel: string,
  ) {
    return (
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex items-center justify-between gap-2">
          <h3 className="text-micro font-semibold uppercase tracking-wide text-olive-slate">
            {heading}
          </h3>
          <span className="text-micro text-muted">Overall Career</span>
        </div>
        {items.length === 0 ? (
          <p className="text-caption text-muted">{emptyLabel}</p>
        ) : (
          <ul className="divide-y divide-border-subtle">
            {items.map((item) => {
              const isSelected = selectedPlayerIds.includes(item.player_id)
              const isDisabled = isSelected || limitReached
              const actionLabel = isSelected
                ? `${item.name} is already selected`
                : limitReached
                  ? `Maximum of five players reached. Remove a player to add ${item.name}`
                  : `Add ${item.name} to comparison`
              return (
                <li
                  key={item.player_id}
                  className="flex items-center justify-between gap-2 py-1.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-caption font-medium text-ink" title={item.name}>
                      {item.name}
                    </p>
                    <p className="text-micro tabular-nums text-muted">
                      {formatMetric(item.value)} {item.metricLabel}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label={actionLabel}
                    title={actionLabel}
                    disabled={isDisabled}
                    onClick={() =>
                      onAddPlayer({
                        player_id: item.player_id,
                        displayName: item.name,
                        source_names: [item.name],
                      })
                    }
                    className="inline-flex shrink-0 items-center gap-1 rounded-control border border-border-default px-2 py-1 text-micro font-medium text-ink transition-colors hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                  >
                    {isSelected ? (
                      'Selected'
                    ) : (
                      <>
                        <Plus aria-hidden="true" size={12} /> Add
                      </>
                    )}
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    )
  }

  return (
    <section
      aria-label="Recommended players"
      className="mt-4 rounded-card border border-border-subtle bg-subtle/40 p-4"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-heading text-body font-medium text-ink">Recommended players</h2>
          <p className="text-micro text-muted">
            Overall career rankings from the overview API — not filtered by the selected comparison format.
          </p>
        </div>
        {limitReached && (
          <span className="text-micro font-medium text-olive-slate">
            Maximum of five players reached.
          </span>
        )}
      </div>

      {status === 'loading' ? (
        <p role="status" className="text-caption text-muted">
          Loading recommendations...
        </p>
      ) : status === 'error' ? (
        <div role="alert" className="flex flex-col items-start gap-2 text-caption text-muted">
          <span>Could not load player recommendations. You can still search the full directory above.</span>
          <button
            type="button"
            onClick={() => {
              setStatus('loading')
              setRetryToken((token) => token + 1)
            }}
            className="rounded-control border border-border-default px-2 py-1 text-micro font-medium text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Retry recommendations
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-4 sm:flex-row sm:gap-6">
          {renderGroup(
            'Top Run Scorers',
            scorers,
            'No top run scorer rankings are available from the overview API.',
          )}
          {renderGroup(
            'Top Wicket Takers',
            wicketTakers,
            'No top wicket taker rankings are available from the overview API.',
          )}
        </div>
      )}
    </section>
  )
}

export default PlayerRecommendations
