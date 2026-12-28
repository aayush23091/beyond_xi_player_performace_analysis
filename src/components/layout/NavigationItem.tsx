import type { LucideIcon } from 'lucide-react'

interface NavigationItemProps {
  label: string
  icon: LucideIcon
  active: boolean
  /** Compact icon-only rail: hides the label and shows a tooltip on hover/focus. */
  collapsed?: boolean
  onClick: () => void
}

function NavigationItem({ label, icon: Icon, active, collapsed = false, onClick }: NavigationItemProps) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-current={active ? 'page' : undefined}
      onClick={onClick}
      className={`group relative flex min-h-10 w-full items-center rounded-md border-l-2 text-left text-caption transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${collapsed ? 'justify-center px-0' : 'gap-3 px-3'
        } ${active
          ? 'border-sage bg-white/5 text-white'
          : 'border-transparent text-white opacity-70 hover:bg-white/5 hover:opacity-100'
        }`}
    >
      <Icon aria-hidden="true" size={16} strokeWidth={1.7} className="shrink-0" />
      {!collapsed && <span className="truncate">{label}</span>}
      {collapsed && (
        <span
          role="tooltip"
          className="pointer-events-none invisible absolute left-full top-1/2 z-30 ml-3 -translate-y-1/2 whitespace-nowrap rounded-md bg-forest px-2.5 py-1.5 text-caption text-white opacity-0 shadow-popover ring-1 ring-white/10 transition-opacity duration-150 group-hover:visible group-hover:opacity-100 group-focus-visible:visible group-focus-visible:opacity-100"
        >
          {label}
        </span>
      )}
    </button>
  )
}

export default NavigationItem
