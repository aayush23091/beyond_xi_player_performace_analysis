import { Activity, CalendarDays, Layers3, UsersRound } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { OverviewResponse } from '../../../types/api'
import { formatCompactNumber, getFormatLabel } from '../overviewData'

interface KpiItem {
  label: string
  value: string
  description: string
  icon: LucideIcon
}

interface KpiCardsProps {
  overview: OverviewResponse
}

function KpiCards({ overview }: KpiCardsProps) {
  const items: KpiItem[] = [
    {
      label: 'Players Analysed',
      value: formatCompactNumber(overview.summary.total_players),
      description: 'Players in MongoDB',
      icon: UsersRound,
    },
    {
      label: 'Matches Analysed',
      value: formatCompactNumber(overview.summary.total_matches),
      description: 'Matches in MongoDB',
      icon: CalendarDays,
    },
    {
      label: 'Total Runs',
      value: formatCompactNumber(overview.summary.total_runs),
      description: 'Career batting runs',
      icon: Layers3,
    },
    {
      label: 'Total Wickets',
      value: formatCompactNumber(overview.summary.total_wickets),
      description: formatDescription(overview),
      icon: Activity,
    },
  ]

  return (
    <section aria-label="Dashboard summary" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {items.map(({ label, value, description, icon: Icon }) => (
        <article key={label} className="surface-card flex min-h-[6.25rem] flex-col justify-between px-4 py-3.5">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-micro font-medium uppercase tracking-[0.08em] text-olive-slate">{label}</h3>
            <Icon aria-hidden="true" size={15} strokeWidth={1.7} className="shrink-0 text-bronze" />
          </div>
          <p className="mt-2 font-heading text-title font-semibold leading-tight text-ink">{value}</p>
          <p className="mt-1 text-micro leading-relaxed text-muted">{description}</p>
        </article>
      ))}
    </section>
  )
}

function formatDescription(overview: OverviewResponse): string {
  const formats = overview.format_distribution
    .filter((entry) => entry.matches > 0)
    .map((entry) => getFormatLabel(entry.format))
  return formats.length > 0 ? formats.join(' · ') : 'Available formats'
}

export default KpiCards
