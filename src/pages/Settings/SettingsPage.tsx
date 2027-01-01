import { useState, type FormEvent } from 'react'
import {
  Check,
  CircleCheck,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  ShieldCheck,
  X,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { AuthAlert } from '../../components/auth/AuthAlert'
import { AuthField } from '../../components/auth/AuthField'
import { AuthSubmit } from '../../components/auth/AuthSubmit'
import { useAuth } from '../../features/auth/AuthContext'
import { ApiError } from '../../lib/apiClient'
import { getApiErrorMessage } from '../../lib/apiErrors'

const PASSWORD_RULES = [
  { id: 'length', label: '8+ characters', test: (value: string) => value.length >= 8 },
  { id: 'uppercase', label: 'Uppercase letter', test: (value: string) => /[A-Z]/.test(value) },
  { id: 'lowercase', label: 'Lowercase letter', test: (value: string) => /[a-z]/.test(value) },
  { id: 'number', label: 'Number', test: (value: string) => /\d/.test(value) },
  {
    id: 'symbol',
    label: 'Special character',
    test: (value: string) => /[^A-Za-z0-9]/.test(value),
  },
] as const

const MAX_PASSWORD_LENGTH = 128

interface PasswordValues {
  currentPassword: string
  newPassword: string
  confirmPassword: string
}

interface PasswordErrors {
  currentPassword?: string
  newPassword?: string
  confirmPassword?: string
}

function validatePasswordForm(
  currentPassword: string,
  newPassword: string,
  confirmPassword: string,
): PasswordErrors {
  const errors: PasswordErrors = {}

  if (!currentPassword) {
    errors.currentPassword = 'Enter your current password.'
  }

  if (!newPassword) {
    errors.newPassword = 'Enter a new password.'
  } else if (newPassword === currentPassword) {
    errors.newPassword = 'New password must be different from your current password.'
  } else if (newPassword.length < 8) {
    errors.newPassword = 'Password must be at least 8 characters.'
  } else if (newPassword.length > MAX_PASSWORD_LENGTH) {
    errors.newPassword = `Password must be ${MAX_PASSWORD_LENGTH} characters or fewer.`
  } else if (!/[A-Z]/.test(newPassword)) {
    errors.newPassword = 'Password must include an uppercase letter.'
  } else if (!/[a-z]/.test(newPassword)) {
    errors.newPassword = 'Password must include a lowercase letter.'
  } else if (!/\d/.test(newPassword)) {
    errors.newPassword = 'Password must include a number.'
  } else if (!/[^A-Za-z0-9]/.test(newPassword)) {
    errors.newPassword = 'Password must include a special character.'
  }

  if (!confirmPassword) {
    errors.confirmPassword = 'Confirm your new password.'
  } else if (confirmPassword !== newPassword) {
    errors.confirmPassword = 'Passwords do not match.'
  }

  return errors
}

function getPasswordStrength(password: string): {
  label: string
  theme: 'weak' | 'fair' | 'strong' | 'very-strong'
  filled: number
} {
  const met = PASSWORD_RULES.filter((rule) => rule.test(password)).length
  const label =
    met <= 2 ? 'Weak' : met === 3 ? 'Fair' : met === 4 ? 'Strong' : 'Very strong'
  const theme =
    met <= 2 ? 'weak' : met === 3 ? 'fair' : met === 4 ? 'strong' : 'very-strong'
  const filled = Math.min(4, Math.ceil((met / PASSWORD_RULES.length) * 4))
  return { label, theme, filled }
}

const strengthBarTheme: Record<string, string> = {
  weak: 'bg-red-700',
  fair: 'bg-bronze',
  strong: 'bg-sage',
  'very-strong': 'bg-forest',
}

function PasswordStrength({ password }: { password: string }) {
  if (!password) return null

  const { label, theme, filled } = getPasswordStrength(password)

  return (
    <div className="rounded-control border border-border-subtle bg-subtle px-3 py-2">
      <div className="flex items-center justify-between gap-3">
        <span className="text-micro font-medium text-olive-slate">
          Password strength
        </span>
        <span className="text-micro font-medium text-muted">{label}</span>
      </div>
      <div className="mt-2 flex gap-1" aria-hidden="true">
        {Array.from({ length: 4 }, (_, index) => (
          <span
            key={index}
            className={`h-1 flex-1 rounded-full ${
              index < filled ? strengthBarTheme[theme] : 'bg-stone'
            }`}
          />
        ))}
      </div>
    </div>
  )
}

function PasswordRules({
  password,
  active,
}: {
  password: string
  active: boolean
}) {
  return (
    <ul className="grid gap-1 sm:grid-cols-2">
      {PASSWORD_RULES.map((rule) => {
        const met = rule.test(password)
        const state = met ? 'is-met' : active ? 'is-unmet' : 'is-idle'
        return (
          <li
            key={rule.id}
            className={`flex items-center gap-1.5 text-micro ${
              state === 'is-met'
                ? 'font-medium text-olive-slate'
                : state === 'is-unmet'
                  ? 'text-red-700'
                  : 'text-muted'
            }`}
          >
            {state === 'is-met' ? (
              <Check size={13} aria-hidden="true" strokeWidth={2} />
            ) : state === 'is-unmet' ? (
              <X size={13} aria-hidden="true" strokeWidth={2} />
            ) : (
              <span className="size-3" aria-hidden="true" />
            )}
            {rule.label}
          </li>
        )
      })}
    </ul>
  )
}

function SettingsLoading() {
  return (
    <div
      className="mx-auto flex w-full max-w-[64rem] animate-pulse flex-col gap-4"
      role="status"
      aria-live="polite"
    >
      <div className="surface-card h-32" />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="surface-card h-64" />
        <div className="surface-card h-64" />
      </div>
      <span className="sr-only">Loading account settings...</span>
      <LoaderCircle size={16} className="sr-only animate-spin" aria-hidden="true" />
    </div>
  )
}

function SettingsPage() {
  const { user, status, changePassword, resetSession } = useAuth()
  const navigate = useNavigate()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showCurrent, setShowCurrent] = useState(false)
  const [showNew, setShowNew] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [errors, setErrors] = useState<PasswordErrors>({})
  const [formError, setFormError] = useState('')
  const [success, setSuccess] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (status === 'loading' || !user) {
    return <SettingsLoading />
  }

  function clearFieldError(field: keyof PasswordErrors) {
    setErrors((current) =>
      current[field] ? { ...current, [field]: undefined } : current,
    )
  }

  function handleCurrentChange(value: string) {
    setCurrentPassword(value)
    setSuccess('')
    setFormError('')
    clearFieldError('currentPassword')
  }

  function handleNewPasswordChange(value: string) {
    setNewPassword(value)
    setSuccess('')
    setFormError('')
    clearFieldError('newPassword')
    clearFieldError('confirmPassword')
  }

  function handleConfirmPasswordChange(value: string) {
    setConfirmPassword(value)
    setSuccess('')
    setFormError('')
    clearFieldError('confirmPassword')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const values: PasswordValues = {
      currentPassword,
      newPassword,
      confirmPassword,
    }
    const nextErrors = validatePasswordForm(
      values.currentPassword,
      values.newPassword,
      values.confirmPassword,
    )
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setFormError('')
    setSuccess('')
    setSubmitting(true)
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      })
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setErrors({})
      setSuccess('Your password has been updated successfully.')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        resetSession()
        navigate('/login', { replace: true })
        return
      }
      setFormError(getApiErrorMessage(error))
    } finally {
      setSubmitting(false)
    }
  }

  function toggle(field: 'current' | 'new' | 'confirm') {
    if (field === 'current') setShowCurrent((visible) => !visible)
    else if (field === 'new') setShowNew((visible) => !visible)
    else setShowConfirm((visible) => !visible)
  }

  const roleLabel = user.role === 'admin' ? 'Administrator' : 'Analyst'

  return (
    <div className="mx-auto flex w-full max-w-[64rem] flex-col gap-4">
      <section className="surface-card flex flex-col gap-4 px-5 py-5 sm:flex-row sm:items-end sm:justify-between sm:px-6">
        <div className="min-w-0">
          <p className="text-micro font-medium uppercase tracking-[0.12em] text-bronze">
            Account settings
          </p>
          <h2 className="mt-1 font-heading text-xl font-semibold text-ink sm:text-2xl">
            Manage your account
          </h2>
          <p className="mt-1 max-w-2xl text-caption leading-relaxed text-muted">
            Review your profile information and keep your sign-in credentials
            current.
          </p>
        </div>
        <Link
          to="/dashboard/profile"
          className="inline-flex min-h-9 shrink-0 items-center justify-center gap-2 rounded-control border border-border-default bg-white px-3 text-caption font-medium text-ink transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
        >
          Edit profile
        </Link>
      </section>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <section
          className="surface-card p-5"
          aria-labelledby="profile-info-heading"
        >
          <h3
            id="profile-info-heading"
            className="font-heading text-title font-semibold text-ink"
          >
            Profile information
          </h3>
          <p className="mt-1 text-micro leading-relaxed text-muted">
            These details are controlled by your account.
          </p>

          <dl className="mt-4 divide-y divide-border-subtle">
            <div className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
              <dt className="text-micro font-medium uppercase tracking-wide text-muted">
                Full name
              </dt>
              <dd className="text-caption font-medium text-ink">{user.full_name}</dd>
            </div>
            <div className="flex flex-col gap-1 py-3">
              <dt className="text-micro font-medium uppercase tracking-wide text-muted">
                Email address
              </dt>
              <dd
                data-testid="settings-email"
                className="break-all text-caption text-ink"
              >
                {user.email}
              </dd>
            </div>
            <div className="flex flex-col gap-1 py-3 last:pb-0">
              <dt className="text-micro font-medium uppercase tracking-wide text-muted">
                Role
              </dt>
              <dd data-testid="settings-role" className="text-caption text-ink">
                {roleLabel}
              </dd>
            </div>
          </dl>

          <p className="mt-3 flex items-start gap-2 border-t border-border-subtle pt-3 text-micro leading-relaxed text-muted">
            <LockKeyhole
              aria-hidden="true"
              size={14}
              strokeWidth={1.8}
              className="mt-0.5 shrink-0"
            />
            Email and role are read-only. Update your name from the profile page.
          </p>

          <Link
            to="/dashboard/profile"
            className="mt-3 inline-flex items-center gap-1.5 text-caption font-medium text-olive-slate underline decoration-1 underline-offset-2 hover:text-bronze focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <KeyRound aria-hidden="true" size={14} strokeWidth={1.8} />
            Go to profile
          </Link>
        </section>

        <section
          className="surface-card p-5"
          aria-labelledby="change-password-heading"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h3
                id="change-password-heading"
                className="font-heading text-title font-semibold text-ink"
              >
                Change password
              </h3>
              <p className="mt-1 text-micro leading-relaxed text-muted">
                Use a strong, unique password that you do not use elsewhere.
              </p>
            </div>
            <span className="flex size-8 shrink-0 items-center justify-center rounded-control border border-border-subtle bg-sand text-olive-slate">
              <ShieldCheck aria-hidden="true" size={15} strokeWidth={1.8} />
            </span>
          </div>

          <form
            className="mt-4 flex flex-col gap-4"
            onSubmit={handleSubmit}
            noValidate
          >
            {formError && <AuthAlert>{formError}</AuthAlert>}
            {success && (
              <div
                role="status"
                className="rounded-control border border-sage/40 bg-sage/10 px-3 py-2 text-caption text-olive-slate"
              >
                <div className="flex items-start gap-2">
                  <CircleCheck
                    aria-hidden="true"
                    size={15}
                    strokeWidth={1.8}
                    className="mt-0.5 shrink-0"
                  />
                  <span>{success}</span>
                </div>
                <p className="mt-1 pl-5 text-micro leading-relaxed text-muted">
                  Existing sessions remain signed in until their tokens expire.
                </p>
              </div>
            )}

            <AuthField
              id="current-password"
              label="Current password"
              type={showCurrent ? 'text' : 'password'}
              value={currentPassword}
              onChange={handleCurrentChange}
              error={errors.currentPassword}
              autoComplete="current-password"
              maxLength={128}
              trailing={
                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => toggle('current')}
                  aria-label={
                    showCurrent ? 'Hide current password' : 'Show current password'
                  }
                  aria-pressed={showCurrent}
                >
                  {showCurrent ? (
                    <EyeOff size={16} aria-hidden="true" />
                  ) : (
                    <Eye size={16} aria-hidden="true" />
                  )}
                </button>
              }
            />

            <AuthField
              id="new-password"
              label="New password"
              type={showNew ? 'text' : 'password'}
              value={newPassword}
              onChange={handleNewPasswordChange}
              error={errors.newPassword}
              autoComplete="new-password"
              maxLength={MAX_PASSWORD_LENGTH}
              trailing={
                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => toggle('new')}
                  aria-label={showNew ? 'Hide new password' : 'Show new password'}
                  aria-pressed={showNew}
                >
                  {showNew ? (
                    <EyeOff size={16} aria-hidden="true" />
                  ) : (
                    <Eye size={16} aria-hidden="true" />
                  )}
                </button>
              }
            />

            <PasswordStrength password={newPassword} />
            <PasswordRules password={newPassword} active={newPassword.length > 0} />

            <AuthField
              id="confirm-password"
              label="Confirm new password"
              type={showConfirm ? 'text' : 'password'}
              value={confirmPassword}
              onChange={handleConfirmPasswordChange}
              error={errors.confirmPassword}
              autoComplete="new-password"
              maxLength={MAX_PASSWORD_LENGTH}
              trailing={
                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => toggle('confirm')}
                  aria-label={
                    showConfirm
                      ? 'Hide confirmation password'
                      : 'Show confirmation password'
                  }
                  aria-pressed={showConfirm}
                >
                  {showConfirm ? (
                    <EyeOff size={16} aria-hidden="true" />
                  ) : (
                    <Eye size={16} aria-hidden="true" />
                  )}
                </button>
              }
            />

            <AuthSubmit loading={submitting} loadingText="Updating password...">
              Update password
            </AuthSubmit>
          </form>

          <p className="mt-3 flex items-start gap-2 text-micro leading-relaxed text-muted">
            <LockKeyhole
              aria-hidden="true"
              size={14}
              strokeWidth={1.8}
              className="mt-0.5 shrink-0"
            />
            Passwords are sent over HTTPS and are not stored in the browser. The
            form is cleared after a successful update.
          </p>
        </section>
      </div>
    </div>
  )
}

export default SettingsPage