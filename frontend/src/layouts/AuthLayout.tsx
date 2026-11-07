import { Layout, Typography } from 'antd'
import { Outlet } from 'react-router-dom'

export function AuthLayout() {
  return (
    <Layout style={{ minHeight: '100vh', justifyContent: 'center', alignItems: 'center', padding: 16 }}>
      <div style={{ width: '100%', maxWidth: 400 }}>
        <Typography.Title level={3} style={{ textAlign: 'center' }}>
          🏸 羽球零打預約平台
        </Typography.Title>
        <Outlet />
      </div>
    </Layout>
  )
}
