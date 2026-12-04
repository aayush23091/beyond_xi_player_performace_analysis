import { Activity, CalendarDays, Layers3, UsersRound } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

interface KpiItem {
  label: string
  value: string
  description: string
  icon: LucideIcon
}

const items: KpiItem[] = [
  { label: 'Players Analysed', value: '—', description: 'Placeholder · Dataset sync pending', icon: UsersRound },
  { label: 'Matches Analysed', value: '—', description: 'Placeholder · International archive', icon: CalendarDays },
  { label: 'Formats Covered', value: '3', description: 'Test · ODI · T20I', icon: Layers3 },
  { label: 'Model Status', value: 'Development', description: 'Model training pending', icon: Activity },
]

function KpiCards() {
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

export default KpiCards
