import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { CricketFormat } from '../components/layout/FormatSelector'
import Header from '../components/layout/Header'
import Sidebar from '../components/layout/Sidebar'

interface DashboardLayoutProps {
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

function DashboardLayout({ children }: DashboardLayoutProps) {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedPage = searchParams.get('page')
  const activePage = slugPages[requestedPage ?? ''] ??
    (requestedPage === 'about' ? 'About the Project' : 'Overview')
  const [format, setFormat] = useState<CricketFormat>('All Formats')
  const isPlayerProfile = activePage === 'Player Profile'
  const isPerformancePrediction = activePage === 'Performance Prediction'

  function navigateTo(page: string, playerId?: string) {
    const nextParams = new URLSearchParams(searchParams)
    if (page === 'Overview') nextParams.delete('page')
    else nextParams.set('page', pageSlugs[page] ?? 'overview')
    if (playerId) nextParams.set('player', playerId)
    else if (page !== 'Player Profile') nextParams.delete('player')
    setSearchParams(nextParams)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  return (
    <div className="min-h-screen bg-sand">
      <Sidebar activePage={activePage} onNavigate={navigateTo} />
      <div
        className="ml-60 flex min-h-screen min-w-0 flex-col max-md:ml-16"
      >
        <Header pageTitle={activePage} format={format} onFormatChange={setFormat} />
        <main
          className={`mx-auto w-full max-w-[90rem] flex-1 ${
            isPerformancePrediction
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
  )
}

export default DashboardLayout
