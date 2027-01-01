import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import type { CricketFormat } from '../components/layout/FormatSelector'
import Header from '../components/layout/Header'
import Sidebar from '../components/layout/Sidebar'
import {
  SidebarContext,
  readStoredSidebarMode,
  writeStoredSidebarMode,
} from '../components/layout/sidebarState'

interface DashboardLayoutProps {
  /** Renders a dedicated account route instead of deriving the page from query params. */
  activePageOverride?: string
  children?: (
    activePage: string,
    onNavigate: (page: string, playerId?: string) => void,
  ) => ReactNode
}

const pageSlugs: Record<string, string> = {
  Overview: 'overview',
  'Player Explorer': 'explorer',
  'Player Profile': 'profile',
  'Player Comparison': 'comparison',
  'Performance Prediction': 'prediction',
  'Historical Analytics': 'history',
  'About the Project': 'about',
}

const slugPages: Record<string, string> = Object.fromEntries(
  Object.entries(pageSlugs).map(([page, slug]) => [slug, page]),
)

/**
 * Shared authenticated dashboard layout.
 * Used by every dashboard route (user, admin, coach, player/profile, workout,
 * analytics pages): the sidebar is rendered once here, not per page.
 */
function DashboardLayout({ activePageOverride, children }: DashboardLayoutProps) {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const requestedPage = searchParams.get('page')
  const activePage =
    activePageOverride ??
    slugPages[requestedPage ?? ''] ??
    (requestedPage === 'about' ? 'About the Project' : 'Overview')
  const [format, setFormat] = useState<CricketFormat>('All Formats')

  // Sidebar collapsed preference: read synchronously from localStorage on the
  // first render so there is no expanded→collapsed flicker after a refresh.
  const [collapsed, setCollapsed] = useState(() => readStoredSidebarMode() === 'collapsed')
  const [mobileOpen, setMobileOpen] = useState(false)

  const toggleSidebar = useCallback(() => {
    setCollapsed((previous) => {
      const next = !previous
      writeStoredSidebarMode(next ? 'collapsed' : 'expanded')
      return next
    })
  }, [])

  const sidebarContextValue = useMemo(
    () => ({ collapsed, toggleSidebar, mobileOpen, setMobileOpen }),
    [collapsed, toggleSidebar, mobileOpen],
  )

  const isPlayerProfile = activePage === 'Player Profile'
  const isPerformancePrediction = activePage === 'Performance Prediction'

  function navigateTo(page: string, playerId?: string) {
    if (page === 'Profile') {
      navigate('/dashboard/profile')
    } else if (page === 'Settings') {
      navigate('/dashboard/settings')
    } else {
      const nextParams = new URLSearchParams(searchParams)
      if (page === 'Overview') nextParams.delete('page')
      else nextParams.set('page', pageSlugs[page] ?? 'overview')
      if (playerId) nextParams.set('player', playerId)
      else if (page !== 'Player Profile') nextParams.delete('player')
      navigate(`/dashboard${nextParams.toString() ? `?${nextParams.toString()}` : ''}`)
    }
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  return (
    <SidebarContext.Provider value={sidebarContextValue}>
      {/* Shared shell: on desktop the sidebar and the content are two grid
          columns. Column 1 is `auto`, so it tracks the sidebar's own w-60/w-19
          width transition; column 2 (`minmax(0, 1fr)`) reclaims the remaining
          width automatically. No fixed margin/padding offset is reserved on the
          content, so the header and page content resize with the sidebar.
          `overflow-x-clip` (not `hidden`) avoids creating a scroll container that
          would break the sidebar's sticky positioning. */}
      <div className="min-h-screen overflow-x-clip bg-sand md:grid md:grid-cols-[auto_minmax(0,1fr)]">
        <Sidebar
          activePage={activePage}
          onNavigate={navigateTo}
          collapsed={collapsed}
          onToggleCollapsed={toggleSidebar}
          mobileOpen={mobileOpen}
          onMobileOpenChange={setMobileOpen}
        />
        <div className="flex min-h-screen min-w-0 flex-col">
          <Header pageTitle={activePage} format={format} onFormatChange={setFormat} />
          <main
            className={`mx-auto w-full min-w-0 max-w-[90rem] flex-1 ${isPerformancePrediction
                ? 'px-5 py-5 max-sm:px-4'
                : isPlayerProfile
                  ? 'px-5 py-5 max-sm:px-4'
                  : 'px-6 py-6 max-sm:px-4'
              }`}
          >
            {children ? (
              children(activePage, navigateTo)
            ) : (
              <h2 className="font-heading text-title font-medium text-ink">{activePage}</h2>
            )}
          </main>
        </div>
      </div>
    </SidebarContext.Provider>
  )
}

export default DashboardLayout
