import { ChevronDown, LogOut, Menu, Settings, UserRound } from 'lucide-react'
import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from 'react'
import { Link, useNavigate } from 'react-router-dom'
import FormatSelector, { type CricketFormat } from './FormatSelector'
import SearchBar from './SearchBar'
import { useAuth } from '../../features/auth/AuthContext'
import { useSidebarContext } from './sidebarState'

interface HeaderProps {
  pageTitle: string
  format: CricketFormat
  onFormatChange: (format: CricketFormat) => void
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter((part) => part.length > 0)
    .map((part) => part.charAt(0).toUpperCase())
    .slice(0, 2)
    .join('') || 'AR'
}

function Header({ pageTitle, format, onFormatChange }: HeaderProps) {
  const { user, status, logout } = useAuth()
  const navigate = useNavigate()
  const [searchValue, setSearchValue] = useState('')
  const [profileOpen, setProfileOpen] = useState(false)
  const profileRef = useRef<HTMLDivElement>(null)
  const { mobileOpen, setMobileOpen } = useSidebarContext()
  const isOverview = pageTitle === 'Overview'
  const isPlayerExplorer = pageTitle === 'Player Explorer'
  const isPlayerProfile = pageTitle === 'Player Profile'
  const isPlayerComparison = pageTitle === 'Player Comparison'
  const isPlayerPrediction = pageTitle === 'Performance Prediction'
  const isHistoricalAnalytics = pageTitle === 'Historical Analytics'
  const isProfile = pageTitle === 'Profile'
  const isSettings = pageTitle === 'Settings'
  const isAccountPage = isProfile || isSettings
  const isAboutProject = pageTitle === 'About the Project'
  const isSamplePage =
    isPlayerExplorer ||
    isPlayerProfile ||
    isPlayerComparison ||
    isPlayerPrediction ||
    isHistoricalAnalytics

  const isAuthenticated = status === 'authenticated' && user !== null
  const displayName = user?.full_name ?? 'Analyst'
  const roleLabel = user?.role === 'admin' ? 'Administrator' : 'Analyst'

  useEffect(() => {
    function dismissProfile(event: PointerEvent) {
      if (!profileRef.current?.contains(event.target as Node)) {
        setProfileOpen(false)
      }
    }

    document.addEventListener('pointerdown', dismissProfile)
    return () => document.removeEventListener('pointerdown', dismissProfile)
  }, [])

  function handleProfileKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      setProfileOpen(false)
    }
  }

  async function handleLogout(event: React.MouseEvent) {
    event.preventDefault()
    setProfileOpen(false)
    try {
      await logout()
    } catch {
      // Logout is stateless; the client session is cleared even if the request
      // fails or the token is already invalid.
    }
    navigate('/', { replace: true })
  }

  function renderGuestControls() {
    return (
      <>
        <Link
          to="/login"
          className="control inline-flex h-9 items-center gap-2 rounded-control px-3 text-caption text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Sign in
        </Link>
        <Link
          to="/signup"
          className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Create account
        </Link>
      </>
    )
  }

  function renderAccountControls() {
    return (
      <div ref={profileRef} className="relative" onKeyDown={handleProfileKeyDown}>
        <button
          type="button"
          aria-expanded={profileOpen}
          aria-haspopup="dialog"
          onClick={() => setProfileOpen((open) => !open)}
          className="control flex h-9 items-center gap-2 px-2 text-caption transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          <span className="flex size-6 items-center justify-center rounded bg-forest text-micro font-medium text-white">
            {initials(displayName)}
          </span>
          <span className="hidden sm:inline">{displayName}</span>
          <ChevronDown aria-hidden="true" size={13} strokeWidth={1.8} />
        </button>
        {profileOpen && (
          <div
            role="dialog"
            aria-label="Account"
            className="absolute right-0 top-full mt-2 w-52 rounded-panel border border-border-default bg-white p-4 shadow-popover"
          >
            <div className="flex items-center gap-3">
              <span className="flex size-9 items-center justify-center rounded-md bg-forest text-white">
                <UserRound aria-hidden="true" size={17} strokeWidth={1.7} />
              </span>
              <div>
                <p className="text-caption font-medium text-ink">{displayName}</p>
                <p className="mt-0.5 text-micro text-muted">{roleLabel}</p>
              </div>
            </div>
            <div className="mt-3 flex flex-col gap-1 border-t border-border-subtle pt-2">
              <Link
                to="/dashboard/profile"
                onClick={() => setProfileOpen(false)}
                className="flex items-center gap-2 rounded-control px-3 py-2 text-caption text-ink transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
              >
                <UserRound aria-hidden="true" size={14} strokeWidth={1.8} />
                Profile
              </Link>
              <Link
                to="/dashboard/settings"
                onClick={() => setProfileOpen(false)}
                className="flex items-center gap-2 rounded-control px-3 py-2 text-caption text-ink transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
              >
                <Settings aria-hidden="true" size={14} strokeWidth={1.8} />
                Settings
              </Link>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="control w-full flex items-center gap-2 rounded-control px-3 text-caption text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
            >
              <LogOut aria-hidden="true" size={15} strokeWidth={1.8} />
              Sign out
            </button>
          </div>
        )}
      </div>
    )
  }

  return (
    <header className="relative z-10 flex flex-wrap items-center justify-between gap-x-5 gap-y-3 border-b border-border-subtle bg-white px-6 py-3 max-sm:px-4">
      <div className="flex min-w-32 items-start gap-3">
        <button
          type="button"
          aria-label="Open navigation"
          aria-expanded={mobileOpen}
          aria-controls="app-sidebar-mobile"
          onClick={() => setMobileOpen(true)}
          className="control flex size-9 shrink-0 items-center justify-center text-ink transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage md:hidden"
        >
          <Menu aria-hidden="true" size={18} strokeWidth={1.8} />
        </button>
        <div className="min-w-0">
          <p className="text-micro tracking-wide text-muted">
            {isPlayerPrediction ? (
              <>
                Overview <span className="px-1 text-stone">›</span> Performance Prediction
              </>
            ) : isPlayerProfile ? (
              <>
                Overview <span className="px-1 text-stone">›</span> Player Explorer
                <span className="px-1 text-stone">›</span> Player Profile
              </>
            ) : isPlayerComparison ? (
              <>
                Overview <span className="px-1 text-stone">›</span> Player Comparison
              </>
            ) : isHistoricalAnalytics ? (
              <>
                Overview <span className="px-1 text-stone">›</span> Historical Analytics
              </>
            ) : (
              <>
                BEYOND XI <span className="px-1 text-stone">›</span> {pageTitle}
              </>
            )}
          </p>
          <h1 className="mt-0.5 font-heading text-title font-semibold leading-tight text-ink">
            {pageTitle}
          </h1>
        </div>
      </div>

      <div className="flex flex-1 flex-wrap items-center justify-end gap-3">
        {isAboutProject ? (
          <span className="rounded-control bg-sand px-2 py-1 text-micro text-muted">
            Methodology &amp; Scope
          </span>
        ) : isAccountPage ? (
          <span className="rounded-control bg-sand px-2 py-1 text-micro text-muted">
            Account
          </span>
        ) : isSamplePage ? (
          <span className="rounded-control bg-sand px-2 py-1 text-micro text-muted">
            API-backed dataset
          </span>
        ) : isOverview ? null : (
          <>
            <SearchBar value={searchValue} onChange={setSearchValue} />
            <FormatSelector value={format} onChange={onFormatChange} />
          </>
        )}
        {status === 'loading' ? null : isAuthenticated ? renderAccountControls() : renderGuestControls()}
      </div>
    </header>
  )
}

export default Header
