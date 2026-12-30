import { CircleAlert } from 'lucide-react'
import type { ReactNode } from 'react'

export function AuthAlert({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="auth-error-box"
    >
      <CircleAlert aria-hidden="true" size={15} className="shrink-0" />
      <span>{children}</span>
    </div>
  )
}