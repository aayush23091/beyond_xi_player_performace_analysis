import { useState, type FormEvent } from 'react'
import {
  CalendarDays,
  CircleCheck,
  LoaderCircle,
  LockKeyhole,
  Pencil,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { AuthAlert } from '../../components/auth/AuthAlert'
import { AuthField } from '../../components/auth/AuthField'
import { AuthSubmit } from '../../components/auth/AuthSubmit'
import { useAuth } from '../../features/auth/AuthContext'
import { ApiError } from '../../lib/apiClient'
import { getApiErrorMessage } from '../../lib/apiErrors'
import type { UserResponse } from '../../types/api'

const MAX_FULL_NAME_LENGTH = 100

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter((part) => part.length > 0)
  if (parts.length === 0) return 'U'
  return parts
    .map((part) => part.charAt(0).toUpperCase())
    .slice(0, 2)
    .join('')
}

function roleLabel(role: UserResponse['role']): string {
  return role === 'admin' ? 'Administrator' : 'Analyst'
}

function formatCreatedAt(value: string | null): string {
  if (!value) return 'Not available'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not available'
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(date)
}

function validateFullName(value: string): string | undefined {
  const trimmed = value.trim()
  if (!trimmed) return 'Enter your full name.'
  if (trimmed.length > MAX_FULL_NAME_LENGTH) {
    return `Full name must be ${MAX_FULL_NAME_LENGTH} characters or fewer.`
  }
  return undefined
}

function ProfileLoading() {
  return (
    <div
      className="mx-auto flex w-full max-w-[64rem] animate-pulse flex-col gap-4"
      role="status"
      aria-live="polite"
    >
      <div className="surface-card h-40" />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="surface-card h-56" />
        <div className="surface-card h-56" />
      </div>
      <span className="sr-only">Loading profile information...</span>
      <LoaderCircle size={16} className="sr-only animate-spin" aria-hidden="true" />
    </div>
  )
}

function ProfilePage() {
  const { user, status, updateProfile, resetSession } = useAuth()
  const navigate = useNavigate()
  const [draftName, setDraftName] = useState<string | null>(null)
  const [errors, setErrors] = useState<{ fullName?: string }>({})
  const [formError, setFormError] = useState('')
  const [success, setSuccess] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (status === 'loading' || !user) {
    return <ProfileLoading />
  }

  const account = user
  const name = draftName ?? account.full_name

  function handleNameChange(value: string) {
    setDraftName(value)
    setSuccess('')
    setFormError('')
    setErrors((current) =>
      current.fullName ? { ...current, fullName: undefined } : current,
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const nextErrors = { fullName: validateFullName(name) }
    setErrors(nextErrors)
    if (nextErrors.fullName) return

    setFormError('')
    setSuccess('')
    setSubmitting(true)
    try {
      const updated = await updateProfile(name.trim())
      setDraftName(updated.full_name)
      setSuccess('Profile updated successfully.')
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

  function handleReset() {
    setDraftName(null)
    setErrors({})
    setFormError('')
    setSuccess('')
  }

  const hasChanges = name.trim() !== account.full_name

  return (
    <div className="mx-auto flex w-full max-w-[64rem] flex-col gap-4">
      <section className="surface-card overflow-hidden">
        <div className="flex flex-col gap-5 bg-forest px-5 py-5 text-white sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            <span
              aria-hidden="true"
              className="flex size-16 shrink-0 items-center justify-center rounded-panel bg-white/10 font-heading text-xl font-semibold tracking-wide"
            >
              {initials(user.full_name)}
            </span>
            <div className="min-w-0">
              <p className="text-micro font-medium uppercase tracking-[0.12em] text-bronze">
                User profile
              </p>
              <h2 className="mt-1 truncate font-heading text-xl font-semibold sm:text-2xl">
                {user.full_name}
              </h2>
              <p className="mt-1 truncate text-caption text-white/70">{user.email}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <span className="rounded-control bg-white/10 px-2 py-1 text-micro text-white/90">
                  {roleLabel(user.role)}
                </span>
                <span className="inline-flex items-center gap-1 rounded-control bg-white/10 px-2 py-1 text-micro text-white/90">
                  <CalendarDays aria-hidden="true" size={12} strokeWidth={1.8} />
                  Member since {formatCreatedAt(user.created_at)}
                </span>
              </div>
            </div>
          </div>
          <Link
            to="/dashboard/settings"
            className="inline-flex min-h-9 items-center justify-center gap-2 rounded-control border border-white/15 bg-white/5 px-3 text-caption font-medium text-white transition-colors hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Account settings
          </Link>
        </div>
      </section>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <section
          className="surface-card p-5"
          aria-labelledby="profile-details-heading"
        >
          <h3
            id="profile-details-heading"
            className="font-heading text-title font-semibold text-ink"
          >
            Account details
          </h3>
          <p className="mt-1 text-micro leading-relaxed text-muted">
            Information kept in sync with your authenticated account.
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
              <dd className="break-all text-caption text-ink">{user.email}</dd>
            </div>
            <div className="flex flex-col gap-1 py-3">
              <dt className="text-micro font-medium uppercase tracking-wide text-muted">
                Role
              </dt>
              <dd className="text-caption text-ink">{roleLabel(user.role)}</dd>
            </div>
            <div className="flex flex-col gap-1 py-3 last:pb-0">
              <dt className="text-micro font-medium uppercase tracking-wide text-muted">
                Account created
              </dt>
              <dd className="text-caption text-ink">
                {formatCreatedAt(user.created_at)}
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
            Email and role are controlled by your account and cannot be changed
            from this page.
          </p>
        </section>

        <section
          className="surface-card p-5"
          aria-labelledby="edit-profile-heading"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h3
                id="edit-profile-heading"
                className="font-heading text-title font-semibold text-ink"
              >
                Edit profile
              </h3>
              <p className="mt-1 text-micro leading-relaxed text-muted">
                Update the display name associated with your account.
              </p>
            </div>
            <span className="flex size-8 shrink-0 items-center justify-center rounded-control border border-border-subtle bg-sand text-olive-slate">
              <Pencil aria-hidden="true" size={15} strokeWidth={1.8} />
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
                className="flex items-start gap-2 rounded-control border border-sage/40 bg-sage/10 px-3 py-2 text-caption text-olive-slate"
              >
                <CircleCheck
                  aria-hidden="true"
                  size={15}
                  strokeWidth={1.8}
                  className="mt-0.5 shrink-0"
                />
                {success}
              </div>
            )}

            <AuthField
              id="profile-full-name"
              label="Full name"
              value={name}
              onChange={handleNameChange}
              error={errors.fullName}
              autoComplete="name"
              maxLength={MAX_FULL_NAME_LENGTH}
              placeholder="Your full name"
            />

            <AuthField
              id="profile-email"
              label="Email address"
              type="email"
              value={user.email}
              onChange={() => undefined}
              readOnly
              className="pr-9"
              trailing={
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-muted"
                >
                  <LockKeyhole size={15} strokeWidth={1.8} />
                </span>
              }
            />
            <p className="-mt-2 text-micro text-muted">
              Email is read-only and is managed by your account.
            </p>

            <AuthField
              id="profile-role"
              label="Role"
              value={roleLabel(user.role)}
              onChange={() => undefined}
              readOnly
              className="pr-9"
              trailing={
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-muted"
                >
                  <LockKeyhole size={15} strokeWidth={1.8} />
                </span>
              }
            />
            <p className="-mt-2 text-micro text-muted">
              Your role is read-only and cannot be changed from this page.
            </p>

            <AuthSubmit loading={submitting} loadingText="Saving...">
              Save changes
            </AuthSubmit>

            <div className="flex items-center justify-between gap-3">
              <p className="text-micro text-muted">
                {hasChanges
                  ? 'You have unsaved changes.'
                  : 'Your profile is up to date.'}
              </p>
              <button
                type="button"
                onClick={handleReset}
                disabled={submitting || !hasChanges}
                className="rounded-control px-2 py-1 text-micro font-medium text-olive-slate transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage disabled:cursor-not-allowed disabled:text-muted"
              >
                Discard changes
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  )
}

export default ProfilePage