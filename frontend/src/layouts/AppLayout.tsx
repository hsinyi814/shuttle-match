import {
  AuditOutlined,
  CalendarOutlined,
  ClockCircleOutlined,
  ProfileOutlined,
  SearchOutlined,
  ShopOutlined,
  TagsOutlined,
  TeamOutlined,
  UserOutlined,
  UsergroupAddOutlined,
} from '@ant-design/icons'
import { Button, Layout, Typography } from 'antd'
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import type { Role } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { BottomNav, type NavItem } from '../components/BottomNav'

const MENU: Record<Role, NavItem[]> = {
  player: [
    { key: '/', label: '找球場', icon: <SearchOutlined /> },
    { key: '/invitations', label: '零打邀約', icon: <TeamOutlined /> },
    { key: '/me/reservations', label: '我的預約', icon: <CalendarOutlined /> },
    { key: '/profile', label: '我的', icon: <UserOutlined /> },
  ],
  venue_owner: [
    { key: '/owner/venues', label: '球場', icon: <ShopOutlined /> },
    { key: '/owner/slots', label: '時段', icon: <ClockCircleOutlined /> },
    { key: '/owner/reservations', label: '預約', icon: <ProfileOutlined /> },
  ],
  admin: [
    { key: '/admin/owners', label: '審核', icon: <AuditOutlined /> },
    { key: '/admin/users', label: '使用者', icon: <UsergroupAddOutlined /> },
    { key: '/admin/levels', label: '分級', icon: <TagsOutlined /> },
  ],
}

/** 手機優先：上方標題列、下方浮起來的導覽列，內容最寬 720px。 */
export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  // 沒登入就導到登入頁。不能回傳空白：RequireAuth 在這一層底下，空白會讓它根本沒機會執行，使用者只會看到白畫面
  if (!user) return <Navigate to="/login" replace state={{ from: pathname }} />

  const items = MENU[user.role]
  // 最長前綴比對，讓 /invitations/12 也會亮起「零打邀約」
  const selected = items
    .filter((i) => (i.key === '/' ? pathname === '/' : pathname.startsWith(i.key)))
    .sort((a, b) => b.key.length - a.key.length)[0]?.key

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '0 16px',
          // 主色往深一點的漸層，改主色時要一起改
          background: 'linear-gradient(135deg, #f26a1b 0%, #ea580c 55%, #d9500a 100%)',
        }}
      >
        <Typography.Text strong style={{ color: '#fff', fontSize: 18 }}>
          揪拍
        </Typography.Text>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
          <Typography.Text ellipsis style={{ color: '#fff', maxWidth: 140 }}>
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
      <Layout.Content style={{ padding: 16, paddingBottom: 96, width: '100%', maxWidth: 720, margin: '0 auto' }}>
        <Outlet />
      </Layout.Content>
      <BottomNav items={items} selected={selected} />
    </Layout>
  )
}
