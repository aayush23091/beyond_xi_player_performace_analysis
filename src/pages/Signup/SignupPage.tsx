import { ArrowRight, Check, Eye, EyeOff, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { AuthAlert } from '../../components/auth/AuthAlert'
import { AuthField } from '../../components/auth/AuthField'
import { AuthSubmit } from '../../components/auth/AuthSubmit'
import { AuthAccountCreatedError, useAuth } from '../../features/auth/AuthContext'
import { buildSafeRedirectPath } from '../../features/auth/redirectUtils'
import { getApiErrorMessage } from '../../lib/apiErrors'
import { AuthShell, AuthLoadingScreen } from '../Auth/AuthShell'

interface SignupValues {
  fullName: string
  email: string
  password: string
  confirmPassword: string
}

interface SignupErrors {
  fullName?: string
  email?: string
  password?: string
  confirmPassword?: string
}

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

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function validateSignup(values: SignupValues): SignupErrors {
  const errors: SignupErrors = {}
  const fullName = values.fullName.trim()
  const email = values.email.trim()

  if (!fullName) {
    errors.fullName = 'Enter your full name.'
  } else if (fullName.length > 100) {
    errors.fullName = 'Full name must be 100 characters or fewer.'
  }

  if (!email) {
    errors.email = 'Enter your email address.'
  } else if (!EMAIL_PATTERN.test(email)) {
    errors.email = 'Enter a valid email address.'
  }

  if (!values.password) {
    errors.password = 'Enter a password.'
  } else if (values.password.length < 8) {
    errors.password = 'Password must be at least 8 characters.'
  } else if (values.password.length > 128) {
    errors.password = 'Password must be 128 characters or fewer.'
  } else if (!PASSWORD_RULES.every((rule) => rule.test(values.password))) {
    errors.password =
      'Password must include an uppercase letter, lowercase letter, number, and special character.'
  }

  if (!values.confirmPassword) {
    errors.confirmPassword = 'Confirm your password.'
  } else if (values.confirmPassword !== values.password) {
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

function PasswordStrength({ password }: { password: string }) {
  if (!password) return null

  const { label, theme, filled } = getPasswordStrength(password)

  return (
    <div className="auth-strength">
      <div className="auth-strength-head">
        <span className="auth-strength-label">Password strength</span>
        <span className="auth-strength-value">{label}</span>
      </div>
      <div className="auth-strength-bars" aria-hidden="true">
        {Array.from({ length: 4 }, (_, index) => (
          <span
            key={index}
            className={`auth-strength-bar${
              index < filled ? ` is-filled is-${theme}` : ''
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
    <ul className="auth-rules">
      {PASSWORD_RULES.map((rule) => {
        const met = rule.test(password)
        const state = met ? 'is-met' : active ? 'is-unmet' : 'is-idle'
        return (
          <li key={rule.id} className={state}>
            {met ? (
              <Check size={13} aria-hidden="true" />
            ) : (
              <X size={13} aria-hidden="true" />
            )}
            {rule.label}
          </li>
        )
      })}
    </ul>
  )
}

function SignupPage() {
  const { signup, status } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const from = buildSafeRedirectPath(location.state?.from as string | null)
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [errors, setErrors] = useState<SignupErrors>({})
  const [formError, setFormError] = useState('')
  const [accountCreated, setAccountCreated] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated') {
    return <Navigate to={from} replace />
  }

  if (status === 'loading') {
    return <AuthLoadingScreen />
  }

  function updateFullName(value: string) {
    setFullName(value)
    setFormError('')
    setAccountCreated(false)
    setErrors((current) =>
      current.fullName ? { ...current, fullName: undefined } : current,
    )
  }

  function updateEmail(value: string) {
    setEmail(value)
    setFormError('')
    setAccountCreated(false)
    setErrors((current) => (current.email ? { ...current, email: undefined } : current))
  }

  function updatePassword(value: string) {
    setPassword(value)
    setFormError('')
    setAccountCreated(false)
    setErrors((current) =>
      current.password || current.confirmPassword
        ? { ...current, password: undefined, confirmPassword: undefined }
        : current,
    )
  }

  function updateConfirmPassword(value: string) {
    setConfirmPassword(value)
    setFormError('')
    setAccountCreated(false)
    setErrors((current) =>
      current.confirmPassword ? { ...current, confirmPassword: undefined } : current,
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    setFormError('')
    setAccountCreated(false)
    const nextErrors = validateSignup({
      fullName,
      email,
      password,
      confirmPassword,
    })
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await signup({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
      })
      setSubmitting(false)
      navigate(from, { replace: true })
    } catch (error) {
      setSubmitting(false)
      if (error instanceof AuthAccountCreatedError) {
        setAccountCreated(true)
        setFormError('Account created. Please sign in to continue.')
      } else {
        setFormError(getApiErrorMessage(error))
      }
    }
  }

  return (
    <AuthShell
      eyebrow="Sign up"
      title="Create your account."
      description="Join Beyond XI to explore player analytics, comparisons, and performance insights."
      onSubmit={handleSubmit}
      form={
        <>
          {formError && (
            <AuthAlert>
              {formError}
              {accountCreated && (
                <>
                  {' '}
                  <Link className="auth-link" to="/login">
                    Sign in
                  </Link>
                </>
              )}
            </AuthAlert>
          )}
          <AuthField
            id="full-name"
            label="Full name"
            value={fullName}
            onChange={updateFullName}
            error={errors.fullName}
            autoComplete="name"
            maxLength={100}
            placeholder="Aayush Sharma"
          />
          <AuthField
            id="email"
            label="Email address"
            type="email"
            value={email}
            onChange={updateEmail}
            error={errors.email}
            placeholder="you@example.com"
            autoComplete="email"
            inputMode="email"
            maxLength={254}
          />
          <AuthField
            id="password"
            label="Password"
            type={showPassword ? 'text' : 'password'}
            value={password}
            onChange={updatePassword}
            error={errors.password}
            autoComplete="new-password"
            maxLength={128}
            trailing={
              <button
                type="button"
                className="auth-password-toggle"
                onClick={() => setShowPassword((visible) => !visible)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? (
                  <EyeOff size={16} aria-hidden="true" />
                ) : (
                  <Eye size={16} aria-hidden="true" />
                )}
              </button>
            }
          />
          <PasswordStrength password={password} />
          <PasswordRules password={password} active={password.length > 0} />
          <AuthField
            id="confirm-password"
            label="Confirm password"
            type={showConfirmPassword ? 'text' : 'password'}
            value={confirmPassword}
            onChange={updateConfirmPassword}
            error={errors.confirmPassword}
            autoComplete="new-password"
            maxLength={128}
            trailing={
              <button
                type="button"
                className="auth-password-toggle"
                onClick={() => setShowConfirmPassword((visible) => !visible)}
                aria-label={
                  showConfirmPassword
                    ? 'Hide confirmation password'
                    : 'Show confirmation password'
                }
              >
                {showConfirmPassword ? (
                  <EyeOff size={16} aria-hidden="true" />
                ) : (
                  <Eye size={16} aria-hidden="true" />
                )}
              </button>
            }
          />
          <AuthSubmit loading={submitting} loadingText="Creating account...">
            Create account
          </AuthSubmit>
        </>
      }
      footer={
        <p>
          Already have an account?{' '}
          <Link className="auth-link" to="/login">
            Sign in <ArrowRight size={13} aria-hidden="true" />
          </Link>
        </p>
      }
    />
  )
}

export default SignupPage