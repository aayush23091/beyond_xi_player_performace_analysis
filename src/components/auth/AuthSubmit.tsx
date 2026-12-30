import { LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'

interface AuthSubmitProps {
  children: ReactNode
  loading?: boolean
  loadingText?: string
  disabled?: boolean
}

export function AuthSubmit({
  children,
  loading = false,
  loadingText = 'Please wait...',
  disabled,
}: AuthSubmitProps) {
  return (
    <button
      type="submit"
      className="auth-submit"
      disabled={disabled || loading}
      aria-busy={loading}
    >
      {loading && <LoaderCircle size={16} aria-hidden="true" className="animate-spin" />}
      {loading ? loadingText : children}
    </button>
  )
}