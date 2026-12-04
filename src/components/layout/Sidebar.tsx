import {
  ChartNoAxesCombined,
  CircleHelp,
  GitCompareArrows,
  History,
  LayoutDashboard,
  UsersRound,
} from 'lucide-react'
import NavigationItem from './NavigationItem'

const navigationItems = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Player Explorer', icon: UsersRound },
  { label: 'Player Comparison', icon: GitCompareArrows },
  { label: 'Performance Prediction', icon: ChartNoAxesCombined },
  { label: 'Historical Analytics', icon: History },
] as const

interface SidebarProps {
  activePage: string
  onNavigate: (page: string) => void
}

function Sidebar({ activePage, onNavigate }: SidebarProps) {
  const isPlayerProfile = activePage === 'Player Profile'

  return (
    <aside
      className="fixed inset-y-0 left-0 z-20 flex w-60 flex-col bg-forest text-white max-md:w-16"
    >
      <div className="flex min-h-[4.25rem] items-center px-4 max-md:justify-center max-md:px-1">
        <a href="/" aria-label="Beyond XI home" className="flex min-w-0 items-center justify-center">
          <img
            src="/beyond-xi-logo-trim.png"
            alt="Beyond XI"
            className="h-14 w-full object-contain max-md:h-10 max-md:w-14"
          />
        </a>
      </div>

      <nav aria-label="Main navigation" className="flex flex-col gap-1 px-3 pt-4 max-md:px-2">
        {navigationItems.map(({ label, icon }) => (
          <NavigationItem
            key={label}
            label={label}
            icon={icon}
            active={activePage === label || (isPlayerProfile && label === 'Player Explorer')}
            onClick={() => onNavigate(label)}
          />
        ))}
      </nav>

      <div className="mt-auto border-t border-white/5 px-5 pb-5 pt-4 max-md:flex max-md:justify-center max-md:px-2">
        <button
          type="button"
          aria-current={activePage === 'About the Project' ? 'page' : undefined}
          aria-label="About the Project"
          onClick={() => onNavigate('About the Project')}
          className={`mb-4 flex min-h-8 w-full items-center gap-2 rounded-md border-l-2 px-2 text-left text-caption transition-colors hover:bg-white/5 max-md:mb-0 max-md:w-auto max-md:justify-center max-md:px-2 ${
            activePage === 'About the Project'
              ? 'border-sage bg-white/5 text-white'
              : 'border-transparent text-white/75'
          }`}
        >
          <CircleHelp aria-hidden="true" size={15} strokeWidth={1.7} className="shrink-0" />
          <span className="max-md:hidden">About the Project</span>
        </button>
        <p className="text-caption leading-relaxed text-white/60 max-md:hidden">
          Understand the game beyond
          <br />
          the numbers.
        </p>
      </div>
    </aside>
  )
}

export default Sidebar
