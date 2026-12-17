/**
 * Authentication state. The JWT is kept in localStorage so a page reload keeps
 * the session; its expiry is checked locally, and the user is re-validated with
 * GET /auth/me at start-up (a deactivated account is logged out at once).
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { TOKEN_KEY } from '../api/client'
import { authApi } from '../api/endpoints'

const AuthContext = createContext(null)

function tokenExpired(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    return !payload.exp || payload.exp * 1000 <= Date.now()
  } catch {
    return true
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [initialising, setInitialising] = useState(true)

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY)
    setUser(null)
  }, [])

  const acceptSession = useCallback((session) => {
    localStorage.setItem(TOKEN_KEY, session.access_token)
    setUser(session.user)
    return session.user
  }, [])

  // Restore the session on first load.
  useEffect(() => {
    const token = localStorage.getItem(TOKEN_KEY)
    if (!token || tokenExpired(token)) {
      localStorage.removeItem(TOKEN_KEY)
      setInitialising(false)
      return
    }
    authApi
      .me()
      .then(setUser)
      .catch(() => localStorage.removeItem(TOKEN_KEY))
      .finally(() => setInitialising(false))
  }, [])

  // The API client signals an expired/invalid token.
  useEffect(() => {
    window.addEventListener('auth:expired', logout)
    return () => window.removeEventListener('auth:expired', logout)
  }, [logout])

  const value = useMemo(
    () => ({
      user,
      initialising,
      isAuthenticated: !!user,
      isAdmin: user?.role === 'ADMIN',
      login: async (email, password) => acceptSession(await authApi.login(email, password)),
      register: async (payload) => acceptSession(await authApi.register(payload)),
      logout,
      setUser,
    }),
    [user, initialising, acceptSession, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
