import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
  updateProfile: vi.fn(),
  changePassword: vi.fn(),
}))

import { getCurrentUser } from './services/auth'
import { AuthProvider } from './features/auth/AuthContext'
import { AppRoutes } from './routes'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'aayush@example.com',
  role: 'user' as const,
  created_at: '2025-01-15T10:00:00Z',
}

function renderApp(entry: string, initialAccessToken?: string | null) {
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
})

describe('protected profile and settings routes', () => {
  it('redirects an unauthenticated user from Profile to the login flow', async () => {
    renderApp('/dashboard/profile')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Welcome back.' })).toBeInTheDocument(),
    )
    expect(screen.queryByLabelText('Full name')).not.toBeInTheDocument()
    expect(mockedGetCurrentUser).not.toHaveBeenCalled()
  })

  it('redirects an unauthenticated user from Settings to the login flow', async () => {
    renderApp('/dashboard/settings')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Welcome back.' })).toBeInTheDocument(),
    )
    expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()
  })

  it('renders the Profile page for an authenticated user', async () => {
    renderApp('/dashboard/profile', 'token-123')

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )
    const profileNav = within(
      screen.getByRole('navigation', { name: 'Main navigation' }),
    ).getByRole('button', { name: 'Profile' })
    expect(profileNav).toHaveAttribute('aria-current', 'page')
  })

  it('renders the Settings page for an authenticated user', async () => {
    renderApp('/dashboard/settings', 'token-123')

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )
    const settingsNav = within(
      screen.getByRole('navigation', { name: 'Main navigation' }),
    ).getByRole('button', { name: 'Settings' })
    expect(settingsNav).toHaveAttribute('aria-current', 'page')
  })
})