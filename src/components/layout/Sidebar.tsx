import {
  ChartNoAxesCombined,
  CircleHelp,
  GitCompareArrows,
  History,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  UserRound,
  UsersRound,
  X,
} from 'lucide-react'
import { useEffect } from 'react'
import NavigationItem from './NavigationItem'

const navigationItems = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Player Explorer', icon: UsersRound },
  { label: 'Player Comparison', icon: GitCompareArrows },
  { label: 'Performance Prediction', icon: ChartNoAxesCombined },
  { label: 'Historical Analytics', icon: History },
  { label: 'Profile', icon: UserRound },
  { label: 'Settings', icon: Settings },
] as const

interface SidebarProps {
  activePage: string
  onNavigate: (page: string) => void
  /** Desktop icon-only rail state. */
  collapsed: boolean
  onToggleCollapsed: () => void
  /** Mobile off-canvas drawer state. */
  mobileOpen: boolean
  onMobileOpenChange: (open: boolean) => void
}

const tooltipClassName =
  'pointer-events-none invisible absolute left-full top-1/2 z-50 ml-3 -translate-y-1/2 whitespace-nowrap rounded-md bg-forest px-2.5 py-1.5 text-caption text-white opacity-0 shadow-popover ring-1 ring-white/10 transition-opacity duration-150 group-hover:visible group-hover:opacity-100 group-focus-visible:visible group-focus-visible:opacity-100'

/**
 * Single sidebar used for the whole authenticated dashboard.
 * - Desktop (md+): fixed rail, expanded (w-60) or compact icon rail (w-19 / 76px).
 * - Mobile (<md): off-canvas drawer opened from the header; selecting a
 *   destination closes it.
 */
function Sidebar({
  activePage,
  onNavigate,
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onMobileOpenChange,
}: SidebarProps) {
  const isPlayerProfile = activePage === 'Player Profile'
  const isAboutActive = activePage === 'About the Project'
  const isActive = (label: string) =>
    activePage === label || (isPlayerProfile && label === 'Player Explorer')

  useEffect(() => {
    if (!mobileOpen) return
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onMobileOpenChange(false)
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [mobileOpen, onMobileOpenChange])

  function handleNavigate(page: string) {
    onNavigate(page)
    onMobileOpenChange(false)
  }

  function renderAboutButton(showLabel: boolean) {
    return (
      <button
        type="button"
        aria-current={isAboutActive ? 'page' : undefined}
        aria-label="About the Project"
        onClick={() => handleNavigate('About the Project')}
        className={`group relative flex min-h-8 w-full items-center rounded-md border-l-2 text-left text-caption transition-colors hover:bg-white/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage ${
          showLabel ? 'gap-2 px-2' : 'justify-center px-0'
        } ${
          isAboutActive
            ? 'border-sage bg-white/5 text-white'
            : 'border-transparent text-white/75'
        }`}
      >
        <CircleHelp aria-hidden="true" size={15} strokeWidth={1.7} className="shrink-0" />
        {showLabel ? (
          <span>About the Project</span>
        ) : (
          <span role="tooltip" className={tooltipClassName}>
            About the Project
          </span>
        )}
      </button>
    )
  }

  return (
    <>
      {/* Mobile backdrop */}
      <div
        aria-hidden="true"
        onClick={() => onMobileOpenChange(false)}
        className={`fixed inset-0 z-30 bg-forest/50 transition-opacity duration-200 md:hidden ${
          mobileOpen ? 'opacity-100' : 'pointer-events-none invisible opacity-0'
        }`}
      />

      {/* Desktop rail: in-flow sticky grid item (expanded w-60 / collapsed w-19).
          It fills the first column of the shared shell grid, so the main content
          column tracks its width automatically during the width transition. */}
      <aside
        id="app-sidebar"
        aria-label="Sidebar"
        className={`sticky top-0 z-40 hidden h-screen shrink-0 self-start flex-col bg-forest text-white transition-[width] duration-200 ease-out md:flex ${
          collapsed ? 'w-19' : 'w-60'
        }`}
      >
        <div
          className={`flex min-h-[4.25rem] items-center ${
            collapsed ? 'flex-col justify-center gap-1 px-2 py-2' : 'justify-between gap-2 px-4'
          }`}
        >
          <a
            href="/"
            aria-label="Beyond XI home"
            onClick={(event) => event.stopPropagation()}
            className="flex min-w-0 items-center justify-center"
          >
            {collapsed ? (
              <span
                aria-hidden="true"
                className="flex size-10 items-center justify-center rounded-md bg-white/10 font-heading text-caption font-semibold tracking-wide text-white"
              >
                XI
              </span>
            ) : (
              <img
                src="/beyond-xi-logo-trim.png"
                alt="Beyond XI"
                className="h-14 w-full object-contain"
              />
            )}
          </a>

          <button
            type="button"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            aria-controls="app-sidebar"
            onClick={onToggleCollapsed}
            className="flex size-8 shrink-0 items-center justify-center rounded-md text-white/70 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            {collapsed ? (
              <PanelLeftOpen aria-hidden="true" size={17} strokeWidth={1.8} />
            ) : (
              <PanelLeftClose aria-hidden="true" size={17} strokeWidth={1.8} />
            )}
          </button>
        </div>

        <nav
          aria-label="Main navigation"
          className={`flex flex-col gap-1 pt-4 ${collapsed ? 'px-2' : 'px-3'}`}
        >
          {navigationItems.map(({ label, icon }) => (
            <NavigationItem
              key={label}
              label={label}
              icon={icon}
              collapsed={collapsed}
              active={isActive(label)}
              onClick={() => handleNavigate(label)}
            />
          ))}
        </nav>

        <div
          className={`mt-auto border-t border-white/5 pb-5 pt-4 ${
            collapsed ? 'px-2' : 'px-5'
          }`}
        >
          {renderAboutButton(!collapsed)}
          {!collapsed && (
            <p className="mt-4 text-caption leading-relaxed text-white/60">
              Understand the game beyond
              <br />
              the numbers.
            </p>
          )}
        </div>
      </aside>

      {/* Mobile off-canvas drawer (always full-width labels, independent from
          the desktop collapsed preference). */}
      <aside
        id="app-sidebar-mobile"
        aria-label="Mobile sidebar"
        aria-hidden={!mobileOpen}
        inert={!mobileOpen}
        className={`fixed inset-y-0 left-0 z-40 flex w-64 max-w-[85vw] flex-col bg-forest text-white transition-transform duration-200 ease-out md:hidden ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex min-h-[4.25rem] items-center justify-between gap-2 px-4">
          <a href="/" aria-label="Beyond XI home" className="flex min-w-0 items-center justify-center">
            <img
              src="/beyond-xi-logo-trim.png"
              alt="Beyond XI"
              className="h-10 w-14 object-contain"
            />
          </a>
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => onMobileOpenChange(false)}
            className="flex size-9 shrink-0 items-center justify-center rounded-md text-white/75 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <X aria-hidden="true" size={18} strokeWidth={1.8} />
          </button>
        </div>

        <nav aria-label="Mobile navigation" className="flex flex-col gap-1 px-3 pt-4">
          {navigationItems.map(({ label, icon }) => (
            <NavigationItem
              key={label}
              label={label}
              icon={icon}
              active={isActive(label)}
              onClick={() => handleNavigate(label)}
            />
          ))}
        </nav>

        <div className="mt-auto border-t border-white/5 px-5 pb-5 pt-4">
          {renderAboutButton(true)}
          <p className="mt-4 text-caption leading-relaxed text-white/60">
            Understand the game beyond
            <br />
            the numbers.
          </p>
        </div>
      </aside>
    </>
  )
}

export default Sidebar
