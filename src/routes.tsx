import { Route, Routes } from 'react-router-dom'
import { useSearchParams } from 'react-router-dom'
import DashboardLayout from './layouts/DashboardLayout'
import { RequireAuth } from './features/auth/RequireAuth'
import ProfilePage from './pages/Profile/ProfilePage'
import SettingsPage from './pages/Settings/SettingsPage'
import OverviewPage from './pages/Overview/OverviewPage'
import PlayerComparisonPage from './pages/PlayerComparison/PlayerComparisonPage'
import PlayerExplorerPage from './pages/PlayerExplorer/PlayerExplorerPage'
import PlayerProfilePage from './pages/PlayerProfile/PlayerProfilePage'
import PerformancePredictionPage from './pages/PerformancePrediction/PerformancePredictionPage'
import HistoricalAnalyticsPage from './pages/HistoricalAnalytics/HistoricalAnalyticsPage'
import AboutProjectPage from './pages/AboutProject/AboutProjectPage'
import LandingPage from './pages/Landing/LandingPage'
import LoginPage from './pages/Login/LoginPage'
import SignupPage from './pages/Signup/SignupPage'
import NotFoundPage from './pages/NotFound/NotFoundPage'

export function DashboardApp() {
  const [searchParams] = useSearchParams()
  const playerId = searchParams.get('player')

  return (
    <DashboardLayout>
      {(activePage, onNavigate) =>
        activePage === 'Overview' ? (
          <OverviewPage onNavigate={onNavigate} />
        ) : activePage === 'Player Explorer' ? (
          <PlayerExplorerPage
            onViewProfile={(player) => {
              onNavigate('Player Profile', player.player_id)
            }}
          />
        ) : activePage === 'Player Profile' ? (
          <PlayerProfilePage playerId={playerId ?? ''} onNavigate={onNavigate} />
        ) : activePage === 'Player Comparison' ? (
          <PlayerComparisonPage onNavigate={onNavigate} initialPlayerId={playerId} />
        ) : activePage === 'Performance Prediction' ? (
          <PerformancePredictionPage initialPlayerId={playerId} />
        ) : activePage === 'Historical Analytics' ? (
          <HistoricalAnalyticsPage onNavigate={onNavigate} />
        ) : activePage === 'About the Project' ? (
          <AboutProjectPage onNavigate={onNavigate} />
        ) : (
          <h2 className="font-heading text-title font-medium text-ink">{activePage}</h2>
        )
      }
    </DashboardLayout>
  )
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/signup" element={<SignupPage />} />
      <Route path="/dashboard" element={<DashboardApp />} />
      <Route
        path="/dashboard/profile"
        element={
          <RequireAuth>
            <DashboardLayout activePageOverride="Profile">
              {() => <ProfilePage />}
            </DashboardLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/dashboard/settings"
        element={
          <RequireAuth>
            <DashboardLayout activePageOverride="Settings">
              {() => <SettingsPage />}
            </DashboardLayout>
          </RequireAuth>
        }
      />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}

export default AppRoutes
