import { ArrowRight, Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { AuthAlert } from '../../components/auth/AuthAlert'
import { AuthField } from '../../components/auth/AuthField'
import { AuthSubmit } from '../../components/auth/AuthSubmit'
import { useAuth } from '../../features/auth/AuthContext'
import { buildSafeRedirectPath } from '../../features/auth/redirectUtils'
import { getApiErrorMessage } from '../../lib/apiErrors'
import { AuthShell, AuthLoadingScreen } from '../Auth/AuthShell'

interface LoginErrors {
  email?: string
  password?: string
}

function validateLogin(email: string, password: string): LoginErrors {
  const errors: LoginErrors = {}
  const trimmedEmail = email.trim()

  if (!trimmedEmail) {
    errors.email = 'Enter your email address.'
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
    errors.email = 'Enter a valid email address.'
  }

  if (!password) {
    errors.password = 'Enter your password.'
  }

  return errors
}

function LoginPage() {
  const { login, status } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const from = buildSafeRedirectPath(location.state?.from as string | null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState<LoginErrors>({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated') {
    return <Navigate to={from} replace />
  }

  if (status === 'loading') {
    return <AuthLoadingScreen />
  }

  function updateEmail(value: string) {
    setEmail(value)
    setFormError('')
    setErrors((current) =>
      current.email ? { ...current, email: undefined } : current,
    )
  }

  function updatePassword(value: string) {
    setPassword(value)
    setFormError('')
    setErrors((current) =>
      current.password ? { ...current, password: undefined } : current,
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    setFormError('')
    const nextErrors = validateLogin(email, password)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await login({ email: email.trim(), password })
      setSubmitting(false)
      navigate(from, { replace: true })
    } catch (error) {
      setSubmitting(false)
      setFormError(getApiErrorMessage(error))
    }
  }

  return (
    <AuthShell
      eyebrow="Login"
      title="Welcome back."
      description="Sign in to continue to your Beyond XI workspace."
      onSubmit={handleSubmit}
      form={
        <>
          {formError && <AuthAlert>{formError}</AuthAlert>}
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
            autoComplete="current-password"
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
          <AuthSubmit
            loading={submitting}
            loadingText="Signing in..."
          >
            Sign in
          </AuthSubmit>
        </>
      }
      footer={
        <p>
          No account yet?{' '}
          <Link className="auth-link" to="/signup">
            Create an account <ArrowRight size={13} aria-hidden="true" />
          </Link>
        </p>
      }
    />
  )
}

export default LoginPage