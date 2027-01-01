import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'

type ForbiddenReason = 'admin' | 'general'

interface ForbiddenPageProps {
  reason?: ForbiddenReason
}

function ForbiddenPage({ reason = 'general' }: ForbiddenPageProps) {
  const isAdminRoute = reason === 'admin'

  return (
    <main
      data-testid="forbidden-page"
      className="flex min-h-screen flex-col items-center justify-center p-6 text-center"
    >
      <div className="max-w-lg surface-card p-8 md:p-12 gap-5">
        <h2 className="font-heading text-title font-semibold text-ink">
          {isAdminRoute ? 'Administrator access required' : 'Access restricted'}
        </h2>
        <p className="text-caption text-muted leading-relaxed">
          {isAdminRoute
            ? 'Your account does not have administrator privileges. This area is controlled by the server and cannot be unlocked from the frontend.'
            : 'Your account does not have permission to view this page.'}
        </p>

        <div className="flex flex-col sm:flex-row gap-3 justify-center">
          <Link
            to="/dashboard"
            className="control inline-flex h-9 items-center gap-2 rounded-control bg-forest px-4 text-caption font-medium text-white hover:bg-olive-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Return to public analytics <ArrowRight size={13} aria-hidden="true" />
          </Link>
          <Link
            to="/"
            className="control inline-flex h-9 items-center gap-2 rounded-control px-4 text-caption font-medium text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            Back to home <ArrowRight size={13} aria-hidden="true" />
          </Link>
        </div>
      </div>
    </main>
  )
}

export { ForbiddenPage }
export type { ForbiddenPageProps }
