/* eslint-disable react-refresh/only-export-components */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  getCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
} from '../../services/auth'
import type { LoginRequest, RegisterRequest, UserResponse } from '../../types/api'

type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated'

interface AuthContextValue {
  user: UserResponse | null
  status: AuthStatus
  isAuthenticated: boolean
  isInitializing: boolean
  isAdmin: boolean
  login: (credentials: LoginRequest) => Promise<UserResponse>
  signup: (payload: RegisterRequest) => Promise<UserResponse>
  logout: () => Promise<void>
  getAccessToken: () => string | null
}

const AuthContext = createContext<AuthContextValue | null>(null)

export class AuthAccountCreatedError extends Error {
  constructor() {
    super('Account created. Please sign in to continue.')
    this.name = 'AuthAccountCreatedError'
  }
}

interface AuthProviderProps {
  children: ReactNode
  initialAccessToken?: string | null
}

export function AuthProvider({
  children,
  initialAccessToken = null,
}: AuthProviderProps) {
  const [user, setUser] = useState<UserResponse | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')
  // The access token is intentionally held in memory only. The backend issues
  // stateless bearer JWTs and has no httpOnly cookie or refresh-token flow, so
  // persisting the token in localStorage/sessionStorage would increase XSS
  // exposure without adding server-side revocation. A refresh requires a
  // re-login; production should move to short-lived httpOnly cookies plus
  // server-side token revocation.
  const tokenRef = useRef<string | null>(initialAccessToken)
  const initialTokenRef = useRef<string | null>(initialAccessToken)

  const clearSession = useCallback(() => {
    tokenRef.current = null
    setUser(null)
    setStatus('unauthenticated')
  }, [])

  useEffect(() => {
    let cancelled = false

    async function bootstrap() {
      if (!initialTokenRef.current) {
        setStatus('unauthenticated')
        return
      }

      setStatus('loading')
      try {
        const currentUser = await getCurrentUser(initialTokenRef.current)
        if (cancelled) return
        setUser(currentUser)
        setStatus('authenticated')
      } catch {
        if (cancelled) return
        clearSession()
      }
    }

    void bootstrap()
    return () => {
      cancelled = true
    }
  }, [clearSession])

  const login = useCallback(
    async (credentials: LoginRequest): Promise<UserResponse> => {
      const tokenResponse = await loginUser(credentials)
      try {
        tokenRef.current = tokenResponse.access_token
        const currentUser = await getCurrentUser(tokenResponse.access_token)
        setUser(currentUser)
        setStatus('authenticated')
        return currentUser
      } catch (error) {
        clearSession()
        throw error
      }
    },
    [clearSession],
  )

  const signup = useCallback(
    async (payload: RegisterRequest): Promise<UserResponse> => {
      await registerUser(payload)

      try {
        const tokenResponse = await loginUser({
          email: payload.email,
          password: payload.password,
        })
        tokenRef.current = tokenResponse.access_token
        const currentUser = await getCurrentUser(tokenResponse.access_token)
        setUser(currentUser)
        setStatus('authenticated')
        return currentUser
      } catch {
        clearSession()
        throw new AuthAccountCreatedError()
      }
    },
    [clearSession],
  )

  const logout = useCallback(async () => {
    try {
      await logoutUser()
    } catch {
      // Logout is stateless. The client-side session is authoritative, so it
      // is cleared even when the request fails or the token is already invalid.
    }
    clearSession()
  }, [clearSession])

  const getAccessToken = useCallback(() => tokenRef.current, [])

  const value: AuthContextValue = {
    user,
    status,
    isAuthenticated: status === 'authenticated' && user !== null,
    isInitializing: status === 'loading',
    isAdmin: status === 'authenticated' && user?.role === 'admin',
    login,
    signup,
    logout,
    getAccessToken,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}