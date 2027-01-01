import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { AuthLoadingScreen } from '../../pages/Auth/AuthShell'
import { buildSafeRedirectPath } from './redirectUtils'
import { useAuth } from './AuthContext'

interface RequireAuthProps {
  children: ReactNode
}

export function RequireAuth({ children }: RequireAuthProps) {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <AuthLoadingScreen />
  }

  if (status === 'unauthenticated') {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: buildSafeRedirectPath(location.pathname + location.search) }}
      />
    )
  }

  return <>{children}</>
}
