import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { AuthLoadingScreen } from '../../pages/Auth/AuthShell'
import { ForbiddenPage } from '../../pages/Auth/ForbiddenPage'
import { useAuth } from './AuthContext'

interface AdminRouteProps {
  children: ReactNode
}

/**
 * Reusable admin route guard.
 *
 * Access is decided exclusively from the verified backend user returned by
 * `/api/v1/auth/me`. A locally stored role is never trusted. Guests are sent
 * to Login with their original destination; authenticated non-admins receive a
 * consistent forbidden page instead of the admin content.
 */
export function AdminRoute({ children }: AdminRouteProps) {
  const { status, user } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <AuthLoadingScreen />
  }

  if (status !== 'authenticated' || !user) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname + location.search }}
      />
    )
  }

  if (user.role !== 'admin') {
    return <ForbiddenPage reason="admin" />
  }

  return <>{children}</>
}
