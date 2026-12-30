import { ChartNoAxesCombined, GitCompareArrows, LoaderCircle, Search } from 'lucide-react'
import type { FormEvent, ReactNode } from 'react'

import './auth.css'

interface AuthShellProps {
  eyebrow: string
  title: string
  description: string
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  form: ReactNode
  footer: ReactNode
}

const asideFeatures = [
  { icon: Search, label: 'Player analytics' },
  { icon: GitCompareArrows, label: 'Head-to-head comparison' },
  { icon: ChartNoAxesCombined, label: 'Performance insights' },
]

export function AuthLoadingScreen() {
  return (
    <main className="auth-page auth-loading-page">
      <div className="auth-loading-card" role="status" aria-live="polite">
        <LoaderCircle
          size={22}
          className="auth-loading-spinner animate-spin"
          aria-hidden="true"
        />
        <span>Loading session...</span>
      </div>
    </main>
  )
}

export function AuthShell({
  eyebrow,
  title,
  description,
  onSubmit,
  form,
  footer,
}: AuthShellProps) {
  return (
    <main className="auth-page">
      <div className="auth-backdrop" aria-hidden="true">
        <svg className="auth-float auth-float--ball" viewBox="0 0 80 80">
          <circle cx="40" cy="40" r="34" className="auth-float-fill" />
          <path d="M18 40c14-12 30-12 44 0" className="auth-float-stroke" />
          <path d="M18 40c14 12 30 12 44 0" className="auth-float-stroke" />
        </svg>

        <svg className="auth-float auth-float--bat" viewBox="0 0 90 160">
          <rect x="38" y="4" width="14" height="62" rx="6" className="auth-float-fill" />
          <rect x="30" y="62" width="30" height="86" rx="8" className="auth-float-fill" />
          <rect x="34" y="144" width="22" height="12" rx="4" className="auth-float-fill" />
        </svg>

        <svg className="auth-float auth-float--stumps" viewBox="0 0 120 150">
          <rect x="24" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="56" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="88" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="18" y="16" width="84" height="6" rx="3" className="auth-float-fill" />
          <rect x="18" y="136" width="84" height="6" rx="3" className="auth-float-fill" />
        </svg>

        <svg className="auth-float auth-float--ball auth-float--small" viewBox="0 0 80 80">
          <circle cx="40" cy="40" r="34" className="auth-float-fill" />
          <path d="M18 40c14-12 30-12 44 0" className="auth-float-stroke" />
        </svg>

        <svg className="auth-float auth-float--stumps auth-float--tiny" viewBox="0 0 120 150">
          <rect x="24" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="56" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="88" y="24" width="8" height="108" rx="3" className="auth-float-fill" />
          <rect x="18" y="16" width="84" height="6" rx="3" className="auth-float-fill" />
        </svg>
      </div>

      <div className="auth-card">
        <aside className="auth-aside">
          <div className="auth-aside-brand">
            <img
              src="/beyond-xi-logo-trim.png"
              alt="Beyond XI"
              className="auth-aside-logo"
            />
          </div>

          <div className="auth-aside-body">
            <span className="auth-aside-eyebrow">
              <i aria-hidden="true" />
              INTERNATIONAL CRICKET ANALYTICS
            </span>
            <p className="auth-aside-quote">
              Understand the game
              <br />
              beyond the numbers.
            </p>
            <ul className="auth-aside-features">
              {asideFeatures.map(({ icon: Icon, label }) => (
                <li key={label}>
                  <Icon aria-hidden="true" size={16} strokeWidth={1.8} />
                  {label}
                </li>
              ))}
            </ul>
          </div>

          <div className="auth-aside-footer">
            <p className="auth-aside-note">Built for clarity.</p>
            <p className="auth-aside-tagline">
              Understand the game beyond the numbers.
            </p>
            <svg
              className="auth-aside-chart"
              viewBox="0 0 220 72"
              role="img"
              aria-label="Illustrative scoring trend"
            >
              <path
                d="M4 64H216"
                className="auth-chart-grid"
              />
              <path
                d="M4 56L48 50L92 40L136 28L184 16L216 8"
                className="auth-chart-line"
              />
              <circle cx="184" cy="16" r="3" className="auth-chart-point" />
            </svg>
          </div>
        </aside>

        <div className="auth-panel">
          <div className="auth-form">
            <span className="auth-eyebrow">
              <i aria-hidden="true" />
              {eyebrow}
            </span>
            <h1 className="auth-title">{title}</h1>
            <p className="auth-description">{description}</p>

            <form className="auth-form-fields" noValidate onSubmit={onSubmit}>
              {form}
            </form>

            <div className="auth-footer">{footer}</div>
          </div>
        </div>
      </div>
    </main>
  )
}