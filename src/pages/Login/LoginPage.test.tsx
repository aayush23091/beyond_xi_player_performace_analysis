import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../lib/apiClient'
import { getCurrentUser, loginUser } from '../../services/auth'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))

import { AuthProvider } from '../../features/auth/AuthContext'
import LoginPage from './LoginPage'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedLoginUser = vi.mocked(loginUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'user@example.com',
  role: 'user' as const,
  created_at: null,
}

type LoginResult = Awaited<ReturnType<typeof loginUser>>

function renderLogin(initialAccessToken?: string | null) {
  return render(
    <AuthProvider initialAccessToken={initialAccessToken}>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/dashboard" element={<div>Dashboard page</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

function fillForm(email: string, password: string) {
  fireEvent.change(screen.getByLabelText('Email address'), {
    target: { value: email },
  })
  fireEvent.change(screen.getByLabelText('Password'), {
    target: { value: password },
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedLoginUser.mockResolvedValue({
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 1800,
  })
  mockedGetCurrentUser.mockResolvedValue(user)
})

describe('LoginPage', () => {
  it('renders the login form and signup link', () => {
    renderLogin()

    expect(screen.getByRole('heading', { name: 'Welcome back.' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Create an account/i }),
    ).toHaveAttribute('href', '/signup')
    expect(
      screen.queryByRole('link', { name: /Forgot password/i }),
    ).not.toBeInTheDocument()
  })

  it('validates empty fields without calling the API', () => {
    renderLogin()

    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(mockedLoginUser).not.toHaveBeenCalled()
  })

  it('validates the email format', () => {
    renderLogin()

    fillForm('not-an-email', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument()
    expect(mockedLoginUser).not.toHaveBeenCalled()
  })

  it('shows and hides the password', () => {
    renderLogin()

    const passwordInput = screen.getByLabelText('Password')
    expect(passwordInput).toHaveAttribute('type', 'password')

    fireEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(passwordInput).toHaveAttribute('type', 'text')

    fireEvent.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(passwordInput).toHaveAttribute('type', 'password')
  })

  it('signs in and redirects to the dashboard', async () => {
    renderLogin()

    fillForm(' user@example.com ', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() =>
      expect(screen.getByText('Dashboard page')).toBeInTheDocument(),
    )
    expect(mockedLoginUser).toHaveBeenCalledWith({
      email: 'user@example.com',
      password: 'StrongPass1!',
    })
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-123')
  })

  it('shows a loading state while the login request is in flight', async () => {
    let resolveLogin: (value: LoginResult) => void = () => undefined
    mockedLoginUser.mockImplementation(
      () =>
        new Promise<LoginResult>((resolve) => {
          resolveLogin = resolve
        }),
    )

    renderLogin()
    fillForm('user@example.com', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    const loadingButton = await screen.findByRole('button', {
      name: /Signing in\.\.\./,
    })
    expect(loadingButton).toBeDisabled()

    resolveLogin({
      access_token: 'token-123',
      token_type: 'bearer',
      expires_in: 1800,
    })

    await waitFor(() =>
      expect(screen.getByText('Dashboard page')).toBeInTheDocument(),
    )
  })

  it('shows a failed login error and stays on the page', async () => {
    mockedLoginUser.mockRejectedValue(
      new ApiError(401, 'Invalid credentials'),
    )

    renderLogin()
    fillForm('user@example.com', 'WrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText('Invalid email or password.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Welcome back.' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
  })

  it('redirects an already authenticated user away from login', async () => {
    renderLogin('existing-token')

    await waitFor(() =>
      expect(screen.getByText('Dashboard page')).toBeInTheDocument(),
    )
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('existing-token')
  })
})