import { Navigate, Outlet, useLocation } from 'react-router-dom'
import type { Role } from '../api/types'
import { useAuth } from './useAuth'

export const HOME_BY_ROLE: Record<Role, string> = {
  player: '/',
  venue_owner: '/owner/venues',
  admin: '/admin/owners',
}

/** 未登入導向登入頁；角色不符導回該角色的首頁。 */
export function RequireAuth({ roles }: { roles?: Role[] }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (roles && !roles.includes(user.role)) return <Navigate to={HOME_BY_ROLE[user.role]} replace />
  return <Outlet />
}
