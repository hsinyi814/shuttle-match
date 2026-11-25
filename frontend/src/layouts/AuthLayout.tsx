import { Layout, Typography } from 'antd'
import { Outlet } from 'react-router-dom'

export function AuthLayout() {
  return (
    <Layout style={{ minHeight: '100vh', justifyContent: 'center', alignItems: 'center', padding: 16 }}>
      <div style={{ width: '100%', maxWidth: 400 }}>
        <div style={{ textAlign: 'center', marginBottom: 20 }}>
          <Typography.Title level={2} style={{ margin: 0 }}>
            揪拍
          </Typography.Title>
          <Typography.Text type="secondary" style={{ letterSpacing: 2 }}>
            Shuttle Shuttle
          </Typography.Text>
          <div>
            <Typography.Text type="secondary">找球場，揪球友，一起打球</Typography.Text>
          </div>
        </div>
        <Outlet />
      </div>
    </Layout>
  )
}
