import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import {
  getCurrentUser,
  loginUser,
  registerUser,
} from '../../services/auth'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
}))

import { AuthProvider } from '../../features/auth/AuthContext'
import SignupPage from './SignupPage'

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedLoginUser = vi.mocked(loginUser)
const mockedRegisterUser = vi.mocked(registerUser)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'aayush@example.com',
  role: 'user' as const,
  created_at: null,
}

type RegisterResult = Awaited<ReturnType<typeof registerUser>>

function renderSignup() {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={['/signup']}>
        <Routes>
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/dashboard" element={<div>Dashboard page</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

function fillSignup(
  fullName: string,
  email: string,
  password: string,
  confirmPassword: string,
) {
  fireEvent.change(screen.getByLabelText('Full name'), {
    target: { value: fullName },
  })
  fireEvent.change(screen.getByLabelText('Email address'), {
    target: { value: email },
  })
  fireEvent.change(screen.getByLabelText('Password'), {
    target: { value: password },
  })
  fireEvent.change(screen.getByLabelText('Confirm password'), {
    target: { value: confirmPassword },
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedRegisterUser.mockResolvedValue(user)
  mockedLoginUser.mockResolvedValue({
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 1800,
  })
  mockedGetCurrentUser.mockResolvedValue(user)
})

describe('SignupPage', () => {
  it('renders the signup form, password rules, and login link', () => {
    renderSignup()

    expect(
      screen.getByRole('heading', { name: 'Create your account.' }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Full name')).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByLabelText('Confirm password')).toBeInTheDocument()
    expect(screen.getByText('8+ characters')).toBeInTheDocument()
    expect(screen.getByText('Uppercase letter')).toBeInTheDocument()
    expect(screen.getByText('Special character')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Create account' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Sign in/i }),
    ).toHaveAttribute('href', '/login')
  })

  it('validates all fields without calling the API', () => {
    renderSignup()

    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(screen.getByText('Enter your full name.')).toBeInTheDocument()
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter a password.')).toBeInTheDocument()
    expect(screen.getByText('Confirm your password.')).toBeInTheDocument()
    expect(mockedRegisterUser).not.toHaveBeenCalled()
  })

  it('rejects a mismatched confirmation without calling the API', () => {
    renderSignup()

    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'WeakPass4!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(mockedRegisterUser).not.toHaveBeenCalled()
  })

  it('rejects a password that misses a required character class', () => {
    renderSignup()

    fillSignup('Aayush Sharma', 'aayush@example.com', 'weakpass', 'weakpass')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      screen.getByText(
        'Password must include an uppercase letter, lowercase letter, number, and special character.',
      ),
    ).toBeInTheDocument()
    expect(mockedRegisterUser).not.toHaveBeenCalled()
  })

  it('shows the password strength indicator', async () => {
    renderSignup()

    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'StrongPass1!' },
    })

    expect(await screen.findByText('Very strong')).toBeInTheDocument()
  })

  it('shows and hides both password fields', () => {
    renderSignup()

    const passwordInput = screen.getByLabelText('Password')
    const confirmInput = screen.getByLabelText('Confirm password')

    expect(passwordInput).toHaveAttribute('type', 'password')
    expect(confirmInput).toHaveAttribute('type', 'password')

    fireEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(passwordInput).toHaveAttribute('type', 'text')

    fireEvent.click(
      screen.getByRole('button', { name: 'Show confirmation password' }),
    )
    expect(confirmInput).toHaveAttribute('type', 'text')
  })

  it('registers, establishes a session, and redirects to the dashboard', async () => {
    renderSignup()

    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() =>
      expect(screen.getByText('Dashboard page')).toBeInTheDocument(),
    )

    expect(mockedRegisterUser).toHaveBeenCalledWith({
      full_name: 'Aayush Sharma',
      email: 'aayush@example.com',
      password: 'StrongPass1!',
      confirm_password: 'StrongPass1!',
    })
    expect(mockedRegisterUser.mock.calls[0][0]).not.toHaveProperty('role')
    expect(mockedLoginUser).toHaveBeenCalledWith({
      email: 'aayush@example.com',
      password: 'StrongPass1!',
    })
    expect(mockedGetCurrentUser).toHaveBeenCalledWith('token-123')
  })

  it('shows a duplicate email error without logging in', async () => {
    mockedRegisterUser.mockRejectedValue(
      new ApiError(409, 'Email already registered'),
    )

    renderSignup()
    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByText('An account with this email already exists.'),
    ).toBeInTheDocument()
    expect(mockedLoginUser).not.toHaveBeenCalled()
  })

  it('formats a backend 422 validation error', async () => {
    mockedRegisterUser.mockRejectedValue(
      new ApiError(422, 'Passwords do not match'),
    )

    renderSignup()
    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByText('Passwords do not match'),
    ).toBeInTheDocument()
  })

  it('shows a network error message', async () => {
    mockedRegisterUser.mockRejectedValue(
      new NetworkError(new TypeError('offline')),
    )

    renderSignup()
    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByText(
        'Network error. Check your connection and try again.',
      ),
    ).toBeInTheDocument()
  })

  it('shows a loading state while registration is in flight', async () => {
    let resolveRegister: (value: RegisterResult) => void = () => undefined
    mockedRegisterUser.mockImplementation(
      () =>
        new Promise<RegisterResult>((resolve) => {
          resolveRegister = resolve
        }),
    )

    renderSignup()
    fillSignup('Aayush Sharma', 'aayush@example.com', 'StrongPass1!', 'StrongPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    const loadingButton = await screen.findByRole('button', {
      name: /Creating account\.\.\./,
    })
    expect(loadingButton).toBeDisabled()

    resolveRegister(user)

    await waitFor(() =>
      expect(screen.getByText('Dashboard page')).toBeInTheDocument(),
    )
  })
})