import { Alert, Button, Card, Form, Input } from 'antd'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/errors'
import { HOME_BY_ROLE } from '../auth/RequireAuth'
import { useAuth } from '../auth/useAuth'

// S-01 登入。註冊（含角色選擇）尚未實作，API 已在 src/api/auth.ts。
export function S01Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const onFinish = async (v: { account: string; password: string }) => {
    setLoading(true)
    setError(null)
    try {
      const user = await login(v.account, v.password)
      navigate(from ?? HOME_BY_ROLE[user.role], { replace: true })
    } catch (e) {
      setError(e)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card title="登入">
      {error != null && <Alert type="error" showIcon message={errorMessage(error)} style={{ marginBottom: 16 }} />}
      <Form layout="vertical" onFinish={onFinish}>
        <Form.Item label="帳號" name="account" rules={[{ required: true, message: '請輸入帳號' }]}>
          <Input autoComplete="username" />
        </Form.Item>
        <Form.Item label="密碼" name="password" rules={[{ required: true, message: '請輸入密碼' }]}>
          <Input.Password autoComplete="current-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" block loading={loading}>
          登入
        </Button>
      </Form>
    </Card>
  )
}
