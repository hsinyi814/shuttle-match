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

const ROLES: Role[] = ['player', 'venue_owner', 'admin']

// 瀏覽器裡留下的資料不一定可信（舊版、手動改過），格式不對就當作沒登入，不要讓畫面因此當掉
function isSessionUser(v: unknown): v is SessionUser {
  const u = v as Partial<SessionUser> | null
  return !!u && typeof u.id === 'number' && typeof u.nickname === 'string' && ROLES.includes(u.role as Role)
}

function loadUser(): SessionUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    if (!raw || !localStorage.getItem(TOKEN_KEY)) return null
    const parsed: unknown = JSON.parse(raw)
    return isSessionUser(parsed) ? parsed : null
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
