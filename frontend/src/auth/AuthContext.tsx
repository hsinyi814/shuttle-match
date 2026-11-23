import { createContext, useCallback, useMemo, useState, type ReactNode } from 'react'
import { login as apiLogin } from '../api/auth'
import { TOKEN_KEY } from '../api/client'
import type { Role } from '../api/types'

export interface SessionUser {
  id: number
  nickname: string
  role: Role
}

export interface AuthState {
  user: SessionUser | null
  login: (account: string, password: string) => Promise<SessionUser>
  logout: () => void
  updateUser: (patch: Partial<SessionUser>) => void // 例如 S-02 改暱稱後，同步畫面上方顯示的名稱
}

const USER_KEY = 'session_user'

export const AuthContext = createContext<AuthState | null>(null)

function loadUser(): SessionUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw && localStorage.getItem(TOKEN_KEY) ? (JSON.parse(raw) as SessionUser) : null
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(loadUser)

  const login = useCallback(async (account: string, password: string) => {
    const res = await apiLogin(account, password)
    localStorage.setItem(TOKEN_KEY, res.access_token)
    localStorage.setItem(USER_KEY, JSON.stringify(res.user))
    setUser(res.user)
    return res.user
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    setUser(null)
  }, [])

  const updateUser = useCallback((patch: Partial<SessionUser>) => {
    setUser((prev) => {
      if (!prev) return prev
      const next = { ...prev, ...patch }
      localStorage.setItem(USER_KEY, JSON.stringify(next))
      return next
    })
  }, [])

  const value = useMemo(() => ({ user, login, logout, updateUser }), [user, login, logout, updateUser])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
