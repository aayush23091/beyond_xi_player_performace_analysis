import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, NetworkError } from '../../lib/apiClient'
import {
  changePassword,
  getCurrentUser,
} from '../../services/auth'
import { AuthProvider } from '../../features/auth/AuthContext'
import { RequireAuth } from '../../features/auth/RequireAuth'
import DashboardLayout from '../../layouts/DashboardLayout'
import LoginPage from '../Login/LoginPage'
import SettingsPage from './SettingsPage'

vi.mock('../../services/auth', () => ({
  getCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  logoutUser: vi.fn(),
  updateProfile: vi.fn(),
  changePassword: vi.fn(),
}))

const mockedGetCurrentUser = vi.mocked(getCurrentUser)
const mockedChangePassword = vi.mocked(changePassword)

const user = {
  id: 'user-1',
  full_name: 'Aayush Sharma',
  email: 'aayush@example.com',
  role: 'user' as const,
  created_at: '2025-01-15T10:00:00Z',
}

function renderSettingsRoute(initialAccessToken: string | null = 'token-123') {
  return render(
    <AuthProvider initialAccessToken={initialAccessToken}>
      <MemoryRouter initialEntries={['/dashboard/settings']}>
        <Routes>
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
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

function fillPasswordForm(
  current: string,
  next: string,
  confirm: string,
) {
  fireEvent.change(screen.getByLabelText('Current password'), {
    target: { value: current },
  })
  fireEvent.change(screen.getByLabelText('New password'), {
    target: { value: next },
  })
  fireEvent.change(screen.getByLabelText('Confirm new password'), {
    target: { value: confirm },
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  mockedGetCurrentUser.mockResolvedValue(user)
  mockedChangePassword.mockResolvedValue(undefined)
})

describe('SettingsPage', () => {
  it('renders profile information and the change password form', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    expect(screen.getAllByText('Aayush Sharma').length).toBeGreaterThan(0)
    expect(screen.getByText('aayush@example.com')).toBeInTheDocument()
    expect(screen.getByTestId('settings-role')).toHaveTextContent('Analyst')

    expect(screen.getByLabelText('Current password')).toHaveAttribute(
      'type',
      'password',
    )
    expect(screen.getByLabelText('New password')).toHaveAttribute(
      'type',
      'password',
    )
    expect(screen.getByLabelText('Confirm new password')).toHaveAttribute(
      'type',
      'password',
    )
    expect(screen.getByText('8+ characters')).toBeInTheDocument()
    expect(screen.getByText('Special character')).toBeInTheDocument()
  })

  it('shows and hides each password independently', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Show current password' }))
    expect(screen.getByLabelText('Current password')).toHaveAttribute('type', 'text')
    fireEvent.click(screen.getByRole('button', { name: 'Hide current password' }))
    expect(screen.getByLabelText('Current password')).toHaveAttribute('type', 'password')

    fireEvent.click(screen.getByRole('button', { name: 'Show new password' }))
    expect(screen.getByLabelText('New password')).toHaveAttribute('type', 'text')
    fireEvent.click(screen.getByRole('button', { name: 'Hide new password' }))
    expect(screen.getByLabelText('New password')).toHaveAttribute('type', 'password')

    fireEvent.click(
      screen.getByRole('button', { name: 'Show confirmation password' }),
    )
    expect(screen.getByLabelText('Confirm new password')).toHaveAttribute(
      'type',
      'text',
    )
  })

  it('validates empty fields without calling the API', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(screen.getByText('Enter your current password.')).toBeInTheDocument()
    expect(screen.getByText('Enter a new password.')).toBeInTheDocument()
    expect(screen.getByText('Confirm your new password.')).toBeInTheDocument()
    expect(mockedChangePassword).not.toHaveBeenCalled()
  })

  it('rejects mismatched confirmation without calling the API', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('OldPass1!', 'NewStrong1!', 'OtherPass1!')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(mockedChangePassword).not.toHaveBeenCalled()
  })

  it('rejects weak passwords before submitting', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('OldPass1!', 'weakpass', 'weakpass')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(
      screen.getByText('Password must include an uppercase letter.'),
    ).toBeInTheDocument()
    expect(mockedChangePassword).not.toHaveBeenCalled()
  })

  it('changes the password with the exact backend schema and clears the form', async () => {
    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('OldPass1!', 'NewStrong1!', 'NewStrong1!')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    await waitFor(() =>
      expect(
        screen.getByText('Your password has been updated successfully.'),
      ).toBeInTheDocument(),
    )
    expect(mockedChangePassword).toHaveBeenCalledWith(
      expect.any(String),
      {
        current_password: 'OldPass1!',
        new_password: 'NewStrong1!',
        confirm_password: 'NewStrong1!',
      },
    )
    expect(screen.getByLabelText('Current password')).toHaveValue('')
    expect(screen.getByLabelText('New password')).toHaveValue('')
    expect(screen.getByLabelText('Confirm new password')).toHaveValue('')
  })

  it('surfaces an incorrect current password', async () => {
    mockedChangePassword.mockRejectedValue(
      new ApiError(400, 'Current password is incorrect'),
    )

    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('WrongPass1!', 'NewStrong1!', 'NewStrong1!')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(
      await screen.findByText('Current password is incorrect'),
    ).toBeInTheDocument()
  })

  it('surfaces network errors and keeps the form values', async () => {
    mockedChangePassword.mockRejectedValue(
      new NetworkError(new TypeError('offline')),
    )

    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('OldPass1!', 'NewStrong1!', 'NewStrong1!')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(
      await screen.findByText(
        'Network error. Check your connection and try again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toHaveValue('OldPass1!')
    expect(screen.getByLabelText('New password')).toHaveValue('NewStrong1!')
  })

  it('redirects to the login flow when the session expires during a password change', async () => {
    mockedChangePassword.mockRejectedValue(new ApiError(401, 'Unauthorized'))

    renderSettingsRoute()

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Manage your account' }),
      ).toBeInTheDocument(),
    )

    fillPasswordForm('OldPass1!', 'NewStrong1!', 'NewStrong1!')
    fireEvent.click(screen.getByRole('button', { name: 'Update password' }))

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'Welcome back.' }),
      ).toBeInTheDocument(),
    )
  })
})