import type { LucideIcon } from 'lucide-react'

interface NavigationItemProps {
  label: string
  icon: LucideIcon
  active: boolean
  onClick: () => void
}

function NavigationItem({ label, icon: Icon, active, onClick }: NavigationItemProps) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-current={active ? 'page' : undefined}
      onClick={onClick}
      className={`group flex min-h-10 w-full items-center gap-3 rounded-md border-l-2 px-3 text-left text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
        active
          ? 'border-sage bg-white/5 text-white'
          : 'border-transparent text-white opacity-70 hover:bg-white/5 hover:opacity-100'
      }`}
    >
      <Icon aria-hidden="true" size={16} strokeWidth={1.7} className="shrink-0" />
      <span className="truncate">{label}</span>
    </button>
  )
}

export default NavigationItem
