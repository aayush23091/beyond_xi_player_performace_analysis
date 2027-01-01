import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import type { JSX } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))

import { getCurrentUser } from '../../services/auth'
import { AuthProvider } from './AuthContext'
import { RequireAuth } from './RequireAuth'
import { AdminRoute } from './AdminRoute'
import { buildSafeRedirectPath } from './redirectUtils'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'user@example.com',
  role: 'user' as const,
  created_at: null,
}

const admin = { ...user, email: 'admin@example.com', role: 'admin' as const }

function LocationProbe() {
  const { pathname, state } = useLocation()
  return (
    <div>
      <span data-testid="pathname">{pathname}</span>
      <span data-testid="from">{String(state?.from ?? 'none')}</span>
    </div>
  )
}

function renderAuthRoute(
  initialEntry: string,
  initialAccessToken: string | null,
  element: JSX.Element,
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider initialAccessToken={initialAccessToken}>
        <Routes>
          <Route path="/protected" element={element} />
          <Route path="/login" element={<LocationProbe />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

function renderAdminRoute(
  initialEntry: string,
  initialAccessToken: string | null,
  element: JSX.Element,
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider initialAccessToken={initialAccessToken}>
        <Routes>
          <Route path="/admin" element={<AdminRoute>{element}</AdminRoute>} />
          <Route path="/login" element={<LocationProbe />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('buildSafeRedirectPath', () => {
  it('keeps safe internal paths', () => {
    expect(buildSafeRedirectPath('/dashboard?page=explorer')).toBe(
      '/dashboard?page=explorer',
    )
    expect(buildSafeRedirectPath('/admin')).toBe('/admin')
  })

  it('rejects login/signup to avoid redirect loops', () => {
    expect(buildSafeRedirectPath('/login')).toBe('/dashboard')
    expect(buildSafeRedirectPath('/signup')).toBe('/dashboard')
    expect(buildSafeRedirectPath('/login?from=/x')).toBe('/dashboard')
  })

  it('rejects external and protocol-relative URLs', () => {
    expect(buildSafeRedirectPath('https://evil.com')).toBe('/dashboard')
    expect(buildSafeRedirectPath('//evil.com')).toBe('/dashboard')
    expect(buildSafeRedirectPath('javascript:alert(1)')).toBe('/dashboard')
    expect(buildSafeRedirectPath('')).toBe('/dashboard')
  })
})

describe('RequireAuth', () => {
  it('redirects guests to Login preserving the original destination', async () => {
    renderAuthRoute('/protected?tab=1', null, (
      <RequireAuth><div data-testid="protected">Protected page</div></RequireAuth>
    ))

    await waitFor(() => screen.getByTestId('pathname'))
    expect(screen.getByTestId('pathname')).toHaveTextContent('/login')
    expect(screen.getByTestId('from')).toHaveTextContent('/protected?tab=1')
  })

  it('shows a loading state and does not render protected content while initializing', async () => {
    mockedGetCurrentUser.mockReturnValue(new Promise(() => undefined))

    renderAuthRoute('/protected', 'pending-token', (
      <RequireAuth><div data-testid="protected">Protected page</div></RequireAuth>
    ))

    expect(screen.getByText(/Loading session\.\.\./)).toBeInTheDocument()
    expect(screen.queryByTestId('protected')).not.toBeInTheDocument()
  })

  it('renders protected content for an authenticated user', async () => {
    mockedGetCurrentUser.mockResolvedValue(user)

    renderAuthRoute('/protected', 'token-123', (
      <RequireAuth><div data-testid="protected">Protected page</div></RequireAuth>
    ))

    await waitFor(() => screen.getByTestId('protected'))
    expect(screen.getByTestId('protected')).toHaveTextContent('Protected page')
  })
})

describe('AdminRoute', () => {
  it('redirects guests to Login preserving the original destination', async () => {
    renderAdminRoute('/admin?section=reports', null, (
      <div data-testid="admin">Admin panel</div>
    ))

    await waitFor(() => screen.getByTestId('pathname'))
    expect(screen.getByTestId('pathname')).toHaveTextContent('/login')
    expect(screen.getByTestId('from')).toHaveTextContent('/admin?section=reports')
  })

  it('shows a loading state while the session is being resolved', async () => {
    mockedGetCurrentUser.mockReturnValue(new Promise(() => undefined))

    renderAdminRoute('/admin', 'pending-token', (
      <div data-testid="admin">Admin panel</div>
    ))

    expect(screen.getByText(/Loading session\.\.\./)).toBeInTheDocument()
    expect(screen.queryByTestId('admin')).not.toBeInTheDocument()
  })

  it('forbids an ordinary authenticated user from admin content', async () => {
    mockedGetCurrentUser.mockResolvedValue(user)

    renderAdminRoute('/admin', 'token-123', (
      <div data-testid="admin">Admin panel</div>
    ))

    await waitFor(() => screen.getByTestId('forbidden-page'))
    expect(
      screen.getByRole('heading', { name: /Administrator access required/i }),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('admin')).not.toBeInTheDocument()
  })

  it('renders admin content for an authenticated administrator', async () => {
    mockedGetCurrentUser.mockResolvedValue(admin)

    renderAdminRoute('/admin', 'token-123', (
      <div data-testid="admin">Admin panel</div>
    ))

    await waitFor(() => screen.getByTestId('admin'))
    expect(screen.getByTestId('admin')).toHaveTextContent('Admin panel')
  })
})

describe('AdminRoute role source', () => {
  it('uses the backend user role from /api/v1/auth/me, not frontend state', async () => {
    const account = { ...user, role: 'user' as const }
    mockedGetCurrentUser.mockResolvedValue(account)

    renderAdminRoute('/admin', 'token-123', (
      <div data-testid="admin">Admin panel</div>
    ))

    await waitFor(() => screen.getByTestId('forbidden-page'))
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-123')
    expect(screen.queryByTestId('admin')).not.toBeInTheDocument()
  })
})
