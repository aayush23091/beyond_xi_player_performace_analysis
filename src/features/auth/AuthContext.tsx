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
  changePassword as changePasswordRequest,
  getCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  updateProfile as updateProfileRequest,
} from '../../services/auth'
import { ApiError } from '../../lib/apiClient'
import type {
  ChangePasswordRequest,
  LoginRequest,
  RegisterRequest,
  UserResponse,
} from '../../types/api'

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
  updateProfile: (fullName: string) => Promise<UserResponse>
  changePassword: (payload: ChangePasswordRequest) => Promise<void>
  resetSession: () => void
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

  const resetSession = useCallback(() => {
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
        resetSession()
      }
    }

    void bootstrap()
    return () => {
      cancelled = true
    }
  }, [resetSession])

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
        resetSession()
        throw error
      }
    },
    [resetSession],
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
        resetSession()
        throw new AuthAccountCreatedError()
      }
    },
    [resetSession],
  )

  const logout = useCallback(async () => {
    try {
      await logoutUser()
    } catch {
      // Logout is stateless. The client-side session is authoritative, so it
      // is cleared even when the request fails or the token is already invalid.
    }
    resetSession()
  }, [resetSession])

  const updateProfile = useCallback(
    async (fullName: string): Promise<UserResponse> => {
      const accessToken = tokenRef.current
      if (!accessToken) {
        throw new ApiError(401, 'Unauthorized')
      }
      const updated = await updateProfileRequest(accessToken, { full_name: fullName })
      setUser(updated)
      return updated
    },
    [],
  )

  const changePassword = useCallback(
    async (payload: ChangePasswordRequest): Promise<void> => {
      const accessToken = tokenRef.current
      if (!accessToken) {
        throw new ApiError(401, 'Unauthorized')
      }
      await changePasswordRequest(accessToken, payload)
    },
    [],
  )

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
    updateProfile,
    changePassword,
    resetSession,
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