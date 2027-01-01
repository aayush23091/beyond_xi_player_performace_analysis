import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))
vi.mock('./services/overview', () => ({ getOverview: vi.fn() }))
vi.mock('./services/players', () => ({ getPlayerDirectory: vi.fn() }))
vi.mock('./services/historicalAnalytics', () => ({
  getHistoricalTrends: vi.fn(),
  getDismissalAnalytics: vi.fn(),
}))

import { getCurrentUser, loginUser } from './services/auth'
import { getOverview } from './services/overview'
import { getPlayerDirectory } from './services/players'
import {
  getDismissalAnalytics,
  getHistoricalTrends,
} from './services/historicalAnalytics'
import { AuthProvider } from './features/auth/AuthContext'
import { AppRoutes } from './routes'
import LoginPage from './pages/Login/LoginPage'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedLoginUser = vi.mocked(loginUser)
const mockedGetOverview = vi.mocked(getOverview)
const mockedGetPlayerDirectory = vi.mocked(getPlayerDirectory)
const mockedGetHistoricalTrends = vi.mocked(getHistoricalTrends)
const mockedGetDismissalAnalytics = vi.mocked(getDismissalAnalytics)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'user@example.com',
  role: 'user' as const,
  created_at: null,
}

const overview = {
  summary: { total_players: 42, total_matches: 1200, total_runs: 345678, total_wickets: 9876 },
  format_distribution: [],
  top_scorers: [],
  top_wicket_takers: [],
  recent_matches: [],
  dataset_coverage: {
    mongodb: { matches: 1200, players: 42 },
    parquet: null,
    unique_match_count: 1200,
  },
}

function renderRoutes(entry: string, initialAccessToken?: string | null) {
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <AuthProvider initialAccessToken={initialAccessToken}>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedGetCurrentUser.mockResolvedValue(user)
  mockedLoginUser.mockResolvedValue({
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 1800,
  })
  mockedGetOverview.mockResolvedValue(overview)
  mockedGetPlayerDirectory.mockResolvedValue({
    items: [],
    total_items: 0,
    limit: 10,
    offset: 0,
  })
  mockedGetHistoricalTrends.mockResolvedValue({
    filters: { format: 'all', start_year: null, end_year: null },
    coverage: {
      coverage_start_year: 2001,
      coverage_end_year: 2026,
      first_year: 2001,
      last_year: 2026,
      as_of: '2026-12-30T00:00:00Z',
      coverage_end_partial: false,
      partial_years: [],
    },
    points: [],
  })
  mockedGetDismissalAnalytics.mockResolvedValue({
    filters: { format: 'all', start_year: null, end_year: null },
    items: [],
    total_dismissals: 0,
    coverage: {
      coverage_start_year: 2001,
      coverage_end_year: 2026,
      first_year: 2001,
      last_year: 2026,
      as_of: '2026-12-30T00:00:00Z',
      coverage_end_partial: false,
      partial_years: [],
    },
  })
})

describe('Public routes', () => {
  it('lets guests access the Landing page', async () => {
    renderRoutes('/')

    await waitFor(() =>
      expect(screen.getByText('INTERNATIONAL CRICKET ANALYTICS')).toBeInTheDocument(),
    )
  })

  it('lets guests access the public Overview Dashboard', async () => {
    renderRoutes('/dashboard?page=overview')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument(),
    )
    await waitFor(() => expect(screen.getByText(/Players Analysed/)).toBeInTheDocument())
    expect(screen.queryByRole('link', { name: /Sign in/i })).toBeInTheDocument()
  })

  it('lets guests access Player Explorer', async () => {
    renderRoutes('/dashboard?page=explorer')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Player Explorer' })).toBeInTheDocument(),
    )
  })

  it('lets guests access Historical Analytics', async () => {
    renderRoutes('/dashboard?page=history')

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Historical Analytics' }),
      ).toBeInTheDocument(),
    )
  })

  it('lets guests access About the Project', async () => {
    renderRoutes('/dashboard?page=about')

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'About the Project' }),
      ).toBeInTheDocument(),
    )
  })

  it('does not force guests to register to explore public analytics', async () => {
    renderRoutes('/dashboard?page=explorer')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Player Explorer' })).toBeInTheDocument(),
    )
    expect(screen.queryByText(/Create an account/i)).not.toBeInTheDocument()
  })
})

describe('Login redirect destination', () => {
  it('returns a guest to the originally requested safe destination after login', async () => {
    render(
      <MemoryRouter
        initialEntries={[{ pathname: '/login', state: { from: '/protected?tab=1' } }]}
      >
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/protected" element={<div data-testid="protected">Protected</div>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText('Email address'), {
      target: { value: 'user@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'StrongPass1!' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => screen.getByTestId('protected'))
    expect(mockedLoginUser).toHaveBeenCalledWith({
      email: 'user@example.com',
      password: 'StrongPass1!',
    })
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-123')
    // navigate is not directly asserted; the protected destination renders.
  })

  it('does not let an authenticated user remain on the Login page', async () => {
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider initialAccessToken="existing-token">
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/dashboard" element={<div data-testid="dashboard">Dashboard</div>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    )

    await waitFor(() => screen.getByTestId('dashboard'))
    expect(screen.queryByRole('heading', { name: /Welcome back./i })).not.toBeInTheDocument()
  })

  it('defaults to the dashboard when no safe destination is stored', async () => {
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider initialAccessToken="existing-token">
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/dashboard" element={<div data-testid="dashboard">Dashboard</div>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    )

    await waitFor(() => screen.getByTestId('dashboard'))
  })
})

describe('Sidebar respects available routes', () => {
  it('shows public analytics navigation without admin or account links', async () => {
    renderRoutes('/dashboard?page=overview')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument(),
    )
    const sidebar = screen.getByRole('navigation', { name: 'Main navigation' })
    expect(within(sidebar).getByRole('button', { name: 'Overview' })).toBeInTheDocument()
    expect(
      within(sidebar).queryByRole('button', { name: /Admin/i }),
    ).not.toBeInTheDocument()
    expect(
      within(sidebar).queryByRole('button', { name: /Account/i }),
    ).not.toBeInTheDocument()
  })
})
