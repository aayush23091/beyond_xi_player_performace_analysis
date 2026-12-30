import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../lib/apiClient'
import {
  getCurrentUser,
  loginUser,
  logoutUser,
} from '../../services/auth'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))

import { AuthProvider, useAuth } from './AuthContext'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedLoginUser = vi.mocked(loginUser)
const mockedLogoutUser = vi.mocked(logoutUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'user@example.com',
  role: 'user' as const,
  created_at: null,
}

function storageContents(): string {
  const entries: string[] = []
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index) ?? ''
      entries.push(key, storage.getItem(key) ?? '')
    }
  }
  return entries.join(' ')
}

function Probe() {
  const { user, status, getAccessToken, login, logout } = useAuth()

  return (
    <div>
      <span data-testid="status">{status}</span>
      <span data-testid="user">{user?.email ?? 'none'}</span>
      <span data-testid="token">{getAccessToken() ?? 'none'}</span>
      <button
        type="button"
        onClick={() => {
          void login({
            email: 'user@example.com',
            password: 'StrongPass1!',
          }).catch(() => undefined)
        }}
      >
        Log in
      </button>
      <button type="button" onClick={() => void logout()}>
        Logout
      </button>
    </div>
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedGetCurrentUser.mockResolvedValue(user)
  mockedLoginUser.mockResolvedValue({
    access_token: 'token-new',
    token_type: 'bearer',
    expires_in: 1800,
  })
  mockedLogoutUser.mockResolvedValue({ message: 'logged out' })
})

describe('AuthProvider', () => {
  it('restores the session from an existing token', async () => {
    render(
      <AuthProvider initialAccessToken="token-123">
        <Probe />
      </AuthProvider>,
    )

    expect(screen.getByTestId('status')).toHaveTextContent('loading')

    await waitFor(() =>
      expect(screen.getByTestId('user')).toHaveTextContent('user@example.com'),
    )
    expect(screen.getByTestId('token')).toHaveTextContent('token-123')
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-123')
  })

  it('starts unauthenticated without requesting a session when no token exists', async () => {
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )
    expect(mockedGetCurrentUser).not.toHaveBeenCalled()
  })

  it('clears an invalid restored session', async () => {
    mockedGetCurrentUser.mockRejectedValue(new ApiError(401, 'Invalid token'))

    render(
      <AuthProvider initialAccessToken="bad-token">
        <Probe />
      </AuthProvider>,
    )

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )
    expect(screen.getByTestId('token')).toHaveTextContent('none')
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('bad-token')
  })

  it('establishes a session after a successful login', async () => {
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))

    await waitFor(() =>
      expect(screen.getByTestId('user')).toHaveTextContent('user@example.com'),
    )
    expect(screen.getByTestId('token')).toHaveTextContent('token-new')
    expect(mockedLoginUser).toHaveBeenCalledWith({
      email: 'user@example.com',
      password: 'StrongPass1!',
    })
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-new')
    expect(storageContents()).not.toContain('token-new')
    expect(storageContents()).not.toContain('StrongPass1!')
  })

  it('clears the token when the post-login session check fails', async () => {
    mockedGetCurrentUser.mockRejectedValue(new ApiError(401, 'Invalid token'))

    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )
    expect(screen.getByTestId('token')).toHaveTextContent('none')
  })

  it('clears the user and token on logout', async () => {
    render(
      <AuthProvider initialAccessToken="token-123">
        <Probe />
      </AuthProvider>,
    )

    await waitFor(() =>
      expect(screen.getByTestId('user')).toHaveTextContent('user@example.com'),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Logout' }))

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )
    expect(screen.getByTestId('user')).toHaveTextContent('none')
    expect(screen.getByTestId('token')).toHaveTextContent('none')
    expect(mockedLogoutUser).toHaveBeenCalledTimes(1)
  })

  it('clears the session locally when the logout request fails', async () => {
    mockedLogoutUser.mockRejectedValue(new ApiError(500, 'Server error'))

    render(
      <AuthProvider initialAccessToken="token-123">
        <Probe />
      </AuthProvider>,
    )

    await waitFor(() =>
      expect(screen.getByTestId('user')).toHaveTextContent('user@example.com'),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Logout' }))

    await waitFor(() =>
      expect(screen.getByTestId('status')).toHaveTextContent(
        'unauthenticated',
      ),
    )
    expect(screen.getByTestId('token')).toHaveTextContent('none')
  })
})