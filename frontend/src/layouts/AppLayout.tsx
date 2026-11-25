import { Button, Layout, Menu, Typography } from 'antd'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import type { Role } from '../api/types'
import { useAuth } from '../auth/useAuth'

const MENU: Record<Role, { key: string; label: string }[]> = {
  player: [
    { key: '/', label: '找球場' },
    { key: '/invitations', label: '零打邀約' },
    { key: '/me/reservations', label: '我的預約' },
    { key: '/profile', label: '我的' },
  ],
  venue_owner: [
    { key: '/owner/venues', label: '球場' },
    { key: '/owner/slots', label: '時段' },
    { key: '/owner/reservations', label: '預約' },
  ],
  admin: [
    { key: '/admin/owners', label: '審核' },
    { key: '/admin/users', label: '使用者' },
    { key: '/admin/levels', label: '分級' },
  ],
}

/** 手機優先：上方標題列、下方固定的導覽列，內容最寬 720px。 */
export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  if (!user) return null

  const items = MENU[user.role]
  // 最長前綴比對，讓 /invitations/12 也會亮起「零打邀約」
  const selected = items
    .filter((i) => (i.key === '/' ? pathname === '/' : pathname.startsWith(i.key)))
    .sort((a, b) => b.key.length - a.key.length)[0]?.key

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header
        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 16px' }}
      >
        <Typography.Text strong style={{ color: '#fff', fontSize: 18 }}>
          揪拍
        </Typography.Text>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
          <Typography.Text
            ellipsis
            style={{ color: '#fff', maxWidth: 140 }}
          >
            {user.nickname}
          </Typography.Text>
          <Button
            size="small"
            onClick={() => {
              logout()
              navigate('/login')
            }}
          >
            登出
          </Button>
        </div>
      </Layout.Header>
      <Layout.Content style={{ padding: 16, paddingBottom: 72, width: '100%', maxWidth: 720, margin: '0 auto' }}>
        <Outlet />
      </Layout.Content>
      <Menu
        mode="horizontal"
        selectedKeys={selected ? [selected] : []}
        items={items}
        onClick={(e) => navigate(e.key)}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, justifyContent: 'space-around', borderTop: '1px solid #eee' }}
      />
    </Layout>
  )
}
