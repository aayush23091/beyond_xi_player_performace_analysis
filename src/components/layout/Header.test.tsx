import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))

import { getCurrentUser, logoutUser } from '../../services/auth'
import { AuthProvider } from '../../features/auth/AuthContext'
import Header from './Header'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedLogoutUser = vi.mocked(logoutUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'user@example.com',
  role: 'user' as const,
  created_at: null,
}

const admin = { ...user, email: 'admin@example.com', role: 'admin' as const }

function renderHeader(
  pageTitle: string,
  initialAccessToken?: string | null,
  account: typeof user | typeof admin = user,
) {
  if (initialAccessToken !== undefined) {
    mockedGetCurrentUser.mockResolvedValue(account)
  }
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <AuthProvider initialAccessToken={initialAccessToken}>
        <Header pageTitle={pageTitle} format="All Formats" onFormatChange={vi.fn()} />
      </AuthProvider>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedLogoutUser.mockResolvedValue({ message: 'logged out' })
})

describe('Header authentication state', () => {
  it('shows sign-in and sign-up entry points for guests', async () => {
    renderHeader('Overview')

    await waitFor(() =>
      expect(screen.getByRole('link', { name: /Sign in/i })).toBeInTheDocument(),
    )
    expect(
      screen.getByRole('link', { name: /Create account/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument()
  })

  it('removes Search Player and All Formats controls on the Overview page', async () => {
    renderHeader('Overview')

    await waitFor(() =>
      expect(screen.getByRole('link', { name: /Sign in/i })).toBeInTheDocument(),
    )
    expect(screen.queryByPlaceholderText('Search players...')).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: /Select cricket format/i })).not.toBeInTheDocument()
  })

  it('preserves shared header functionality on other pages', async () => {
    const onFormatChange = vi.fn()
    renderHeader('Player Explorer', undefined, user)

    await waitFor(() =>
      expect(screen.getByRole('link', { name: /Sign in/i })).toBeInTheDocument(),
    )
    expect(screen.getByText('API-backed dataset')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Player Explorer' })).toBeInTheDocument()
    onFormatChange('ODI')
  })

  it('shows the authenticated user name and role from the backend', async () => {
    renderHeader('Overview', 'token-123', user)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Aayush Sharma/i })).toBeInTheDocument(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Aayush Sharma/i }))
    expect(screen.getByText('Analyst')).toBeInTheDocument()
  })

  it('shows administrator role for admin users', async () => {
    renderHeader('Overview', 'token-123', admin)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Aayush Sharma/i })).toBeInTheDocument(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Aayush Sharma/i }))
    expect(screen.getByText('Administrator')).toBeInTheDocument()
  })

  it('signs out and returns to the home page', async () => {
    renderHeader('Overview', 'token-123', user)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Aayush Sharma/i })).toBeInTheDocument(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Aayush Sharma/i }))
    expect(screen.getByRole('button', { name: /Sign out/i })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Sign out/i }))

    await waitFor(() => expect(mockedLogoutUser).toHaveBeenCalledTimes(1))
  })
})
