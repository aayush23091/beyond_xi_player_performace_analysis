import { BrowserRouter, Route, Routes, useSearchParams } from 'react-router-dom'
import DashboardLayout from './layouts/DashboardLayout'
import OverviewPage from './pages/Overview/OverviewPage'
import PlayerComparisonPage from './pages/PlayerComparison/PlayerComparisonPage'
import PlayerExplorerPage from './pages/PlayerExplorer/PlayerExplorerPage'
import PlayerProfilePage from './pages/PlayerProfile/PlayerProfilePage'
import PerformancePredictionPage from './pages/PerformancePrediction/PerformancePredictionPage'
import HistoricalAnalyticsPage from './pages/HistoricalAnalytics/HistoricalAnalyticsPage'
import { players } from './pages/PlayerExplorer/playerData'
import AboutProjectPage from './pages/AboutProject/AboutProjectPage'
import LandingPage from './pages/Landing/LandingPage'
import NotFoundPage from './pages/NotFound/NotFoundPage'

function DashboardApp() {
  const [searchParams] = useSearchParams()
  const playerId = searchParams.get('player')
  const selectedPlayer = players.find((player) => player.id === playerId) ?? players[0]

  return (
    <DashboardLayout>
      {(activePage, onNavigate) =>
        activePage === 'Overview' ? (
          <OverviewPage onNavigate={onNavigate} />
        ) : activePage === 'Player Explorer' ? (
          <PlayerExplorerPage
            onViewProfile={(player) => {
              onNavigate('Player Profile', player.id)
            }}
          />
        ) : activePage === 'Player Profile' ? (
          <PlayerProfilePage player={selectedPlayer} onNavigate={onNavigate} />
        ) : activePage === 'Player Comparison' ? (
          <PlayerComparisonPage onNavigate={onNavigate} />
        ) : activePage === 'Performance Prediction' ? (
          <PerformancePredictionPage />
        ) : activePage === 'Historical Analytics' ? (
          <HistoricalAnalyticsPage
            onNavigate={onNavigate}
            onViewProfile={(playerName) => {
              const player = players.find((item) => item.name === playerName)
              if (player) onNavigate('Player Profile', player.id)
            }}
          />
        ) : activePage === 'About the Project' ? (
          <AboutProjectPage onNavigate={onNavigate} />
        ) : (
          <h2 className="font-heading text-title font-medium text-ink">{activePage}</h2>
        )
      }
    </DashboardLayout>
  )
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/dashboard" element={<DashboardApp />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
