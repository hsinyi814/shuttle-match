import { Alert, Button, Card, Form, Input, Radio, Select, Tabs } from 'antd'
import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { getLevels, register } from '../api/auth'
import { errorMessage } from '../api/errors'
import type { Level } from '../api/types'
import { HOME_BY_ROLE } from '../auth/RequireAuth'
import { useAuth } from '../auth/useAuth'

interface RegisterValues {
  account: string
  password: string
  confirm: string
  nickname: string
  role: 'player' | 'venue_owner'
  level_id?: number
}

// S-01 登入與註冊（含角色選擇：球友或球場方）。
export function S01Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [tab, setTab] = useState<'login' | 'register'>('login')
  const [loginForm] = Form.useForm<{ account: string; password: string }>()
  const [registerForm] = Form.useForm<RegisterValues>()
  const role = Form.useWatch('role', registerForm)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>(null)
  // 球場方註冊成功後要等審核，不能登入，在登入分頁顯示這則說明
  const [pendingNotice, setPendingNotice] = useState(false)
  const [levels, setLevels] = useState<Level[]>([])

  // 分級清單只是選填欄位用的，載入失敗不影響註冊
  useEffect(() => {
    getLevels()
      .then((list) => setLevels([...list].sort((a, b) => a.sort_order - b.sort_order)))
      .catch(() => {})
  }, [])

  const goTab = (key: string) => {
    setTab(key as 'login' | 'register')
    setError(null)
    setPendingNotice(false)
  }

  const doLogin = async (account: string, password: string) => {
    const user = await login(account, password)
    navigate(from ?? HOME_BY_ROLE[user.role], { replace: true })
  }

  const onLogin = async (v: { account: string; password: string }) => {
    setLoading(true)
    setError(null)
    setPendingNotice(false)
    try {
      await doLogin(v.account, v.password)
    } catch (e) {
      setError(e)
    } finally {
      setLoading(false)
    }
  }

  const onRegister = async (v: RegisterValues) => {
    setLoading(true)
    setError(null)
    const account = v.account.trim()
    try {
      await register({
        account,
        password: v.password,
        nickname: v.nickname.trim(),
        role: v.role,
        // 球場方不需要分級
        level_id: v.role === 'player' ? v.level_id : undefined,
      })
    } catch (e) {
      setError(e)
      setLoading(false)
      return
    }

    if (v.role === 'venue_owner') {
      // 球場方註冊後狀態是 pending，要管理員核准才能登入
      loginForm.setFieldsValue({ account, password: '' })
      registerForm.resetFields()
      setPendingNotice(true)
      setTab('login')
      setLoading(false)
      return
    }

    try {
      await doLogin(account, v.password)
    } catch (e) {
      // 帳號已建立但自動登入失敗：請使用者手動登入
      loginForm.setFieldsValue({ account, password: '' })
      registerForm.resetFields()
      setTab('login')
      setError(e)
      setLoading(false)
    }
  }

  return (
    <Card>
      <Tabs
        activeKey={tab}
        onChange={goTab}
        items={[
          { key: 'login', label: '登入' },
          { key: 'register', label: '註冊' },
        ]}
      />
      {pendingNotice && (
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 16 }}
          message="註冊完成，帳號待審核"
          description="球場方帳號需要管理員審核通過後才能登入，請稍後再回來登入。"
        />
      )}
      {error != null && <Alert type="error" showIcon message={errorMessage(error)} style={{ marginBottom: 16 }} />}

      <Form form={loginForm} layout="vertical" onFinish={onLogin} hidden={tab !== 'login'}>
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

      <Form
        form={registerForm}
        layout="vertical"
        onFinish={onRegister}
        hidden={tab !== 'register'}
        initialValues={{ role: 'player' }}
      >
        <Form.Item label="我要註冊成" name="role" rules={[{ required: true }]}>
          <Radio.Group optionType="button" buttonStyle="solid">
            <Radio.Button value="player">球友</Radio.Button>
            <Radio.Button value="venue_owner">球場方</Radio.Button>
          </Radio.Group>
        </Form.Item>
        {role === 'venue_owner' && (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
            message="球場方註冊後需要管理員審核，通過前不能登入"
          />
        )}
        <Form.Item
          label="帳號"
          name="account"
          rules={[
            { required: true, whitespace: true, message: '請輸入帳號' },
            { min: 3, max: 50, message: '帳號長度為 3 到 50 字' },
          ]}
        >
          <Input autoComplete="username" maxLength={50} />
        </Form.Item>
        <Form.Item
          label="密碼"
          name="password"
          rules={[
            { required: true, message: '請輸入密碼' },
            { min: 6, max: 100, message: '密碼長度為 6 到 100 字' },
          ]}
        >
          <Input.Password autoComplete="new-password" maxLength={100} />
        </Form.Item>
        <Form.Item
          label="確認密碼"
          name="confirm"
          dependencies={['password']}
          rules={[
            { required: true, message: '請再輸入一次密碼' },
            ({ getFieldValue }) => ({
              validator: (_, value?: string) =>
                !value || getFieldValue('password') === value ? Promise.resolve() : Promise.reject(new Error('兩次輸入的密碼不一致')),
            }),
          ]}
        >
          <Input.Password autoComplete="new-password" maxLength={100} />
        </Form.Item>
        <Form.Item
          label="暱稱"
          name="nickname"
          rules={[
            { required: true, whitespace: true, message: '請輸入暱稱' },
            { max: 30, message: '暱稱最多 30 字' },
          ]}
        >
          <Input maxLength={30} />
        </Form.Item>
        {role !== 'venue_owner' && (
          <Form.Item label="分級自評（選填）" name="level_id" extra="之後可以在「個人資料」修改；沒有自評分級不能報名邀約">
            <Select
              allowClear
              placeholder="請選擇"
              options={levels.map((l) => ({ value: l.id, label: l.description ? `${l.name}・${l.description}` : l.name }))}
            />
          </Form.Item>
        )}
        <Button type="primary" htmlType="submit" block loading={loading}>
          註冊
        </Button>
      </Form>
    </Card>
  )
}
