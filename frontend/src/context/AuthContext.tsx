import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { fetchCurrentUser, login as loginRequest } from '../api/auth'
import { api, TOKEN_KEY } from '../api/client'
import type { AuthUser } from '../types'

interface AuthContextValue {
  user: AuthUser | null
  loading: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY)
    if (!token) {
      setLoading(false)
      return
    }
    fetchCurrentUser()
      .then(setUser)
      .catch(() => sessionStorage.removeItem(TOKEN_KEY))
      .finally(() => setLoading(false))
  }, [])

  const login = async (username: string, password: string) => {
    const result = await loginRequest(username, password)
    sessionStorage.setItem(TOKEN_KEY, result.access_token)
    const currentUser = await fetchCurrentUser()
    setUser(currentUser)
  }

  const logout = () => {
    sessionStorage.removeItem(TOKEN_KEY)
    delete api.defaults.headers.Authorization
    setUser(null)
  }

  const value = useMemo(
    () => ({ user, loading, login, logout }),
    [user, loading],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
