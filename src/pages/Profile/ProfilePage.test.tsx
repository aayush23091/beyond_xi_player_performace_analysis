import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import {
  getCurrentUser,
  updateProfile,
} from '../../services/auth'
import { AuthProvider } from '../../features/auth/AuthContext'
import { RequireAuth } from '../../features/auth/RequireAuth'
import DashboardLayout from '../../layouts/DashboardLayout'
import LoginPage from '../Login/LoginPage'
import ProfilePage from './ProfilePage'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
  updateProfile: vi.fn(),
  changePassword: vi.fn(),
}))

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedUpdateProfile = vi.mocked(updateProfile)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'aayush@example.com',
  role: 'user' as const,
  created_at: '2025-01-15T10:00:00Z',
}

const updatedUser = { ...user, full_name: 'Updated Name' }

function renderProfileRoute(initialAccessToken: string | null = 'token-123') {
  return render(
    <AuthProvider initialAccessToken={initialAccessToken}>
      <MemoryRouter initialEntries={['/dashboard/profile']}>
        <Routes>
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
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedGetCurrentUser.mockResolvedValue(user)
  mockedUpdateProfile.mockResolvedValue(updatedUser)
})

describe('ProfilePage', () => {
  it('renders the authenticated profile with name, email, role and creation date', async () => {
    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    expect(screen.getAllByText('aayush@example.com').length).toBeGreaterThan(0)
    expect(screen.getByText(/Member since January 15, 2025/)).toBeInTheDocument()
    expect(screen.getByLabelText('Role')).toHaveValue('Analyst')

    const emailInput = screen.getByLabelText('Email address') as HTMLInputElement
    expect(emailInput).toHaveValue('aayush@example.com')
    expect(emailInput).toHaveAttribute('readonly')

    const roleInput = screen.getByLabelText('Role') as HTMLInputElement
    expect(roleInput).toHaveAttribute('readonly')
  })

  it('shows the administrator role label for admin accounts', async () => {
    mockedGetCurrentUser.mockResolvedValue({ ...user, role: 'admin' })
    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByLabelText('Role')).toHaveValue('Administrator'),
    )
    expect(screen.getAllByText('Administrator').length).toBeGreaterThan(0)
  })

  it('shows a loading state while the profile session is being restored', async () => {
    let resolveUser: (value: typeof user) => void = () => undefined
    mockedGetCurrentUser.mockImplementation(
      () =>
        new Promise<typeof user>((resolve) => {
          resolveUser = resolve
        }),
    )

    render(
      <AuthProvider initialAccessToken="token-123">
        <MemoryRouter initialEntries={['/dashboard/profile']}>
          <Routes>
            <Route path="/dashboard/profile" element={<ProfilePage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    )

    expect(screen.getByText('Loading profile information...')).toBeInTheDocument()

    resolveUser(user)
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )
  })

  it('updates the full name through PATCH and updates shared auth state', async () => {
    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    fireEvent.change(screen.getByLabelText('Full name'), {
      target: { value: 'Updated Name' },
    })
    expect(screen.getByLabelText('Full name')).toHaveValue('Updated Name')
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() =>
      expect(screen.getByText('Profile updated successfully.')).toBeInTheDocument(),
    )
    expect(mockedUpdateProfile).toHaveBeenCalledWith(
      expect.any(String),
      { full_name: 'Updated Name' },
    )
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Updated Name/i })).toBeInTheDocument(),
    )
  })

  it('validates an empty name without calling the API', async () => {
    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    fireEvent.change(screen.getByLabelText('Full name'), {
      target: { value: '   ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(screen.getByText('Enter your full name.')).toBeInTheDocument()
    expect(mockedUpdateProfile).not.toHaveBeenCalled()
  })

  it('surfaces backend validation errors', async () => {
    mockedUpdateProfile.mockRejectedValue(
      new ApiError(422, [
        {
          type: 'value_error',
          loc: ['body', 'full_name'],
          msg: 'Value error, Full name must be 100 characters or fewer',
        },
      ]),
    )

    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    fireEvent.change(screen.getByLabelText('Full name'), {
      target: { value: 'Valid Name' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(
      await screen.findByText('Full name must be 100 characters or fewer'),
    ).toBeInTheDocument()
    expect(mockedUpdateProfile).toHaveBeenCalledWith(
      expect.any(String),
      { full_name: 'Valid Name' },
    )
  })

  it('surfaces network errors without losing the entered value', async () => {
    mockedUpdateProfile.mockRejectedValue(new NetworkError(new TypeError('offline')))

    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    fireEvent.change(screen.getByLabelText('Full name'), {
      target: { value: 'Still Entering' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(
      await screen.findByText(
        'Network error. Check your connection and try again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Full name')).toHaveValue('Still Entering')
  })

  it('redirects to the login flow when the session expires during an update', async () => {
    mockedUpdateProfile.mockRejectedValue(new ApiError(401, 'Unauthorized'))

    renderProfileRoute()

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Aayush Sharma' })).toBeInTheDocument(),
    )

    fireEvent.change(screen.getByLabelText('Full name'), {
      target: { value: 'Expired Session' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Welcome back.' })).toBeInTheDocument(),
    )
  })
})