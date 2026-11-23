import { Alert, Button, Card, Descriptions, Form, Input, Radio, Space, Typography, message } from 'antd'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getLevels, getMe, updateMe } from '../api/auth'
import { errorMessage } from '../api/errors'
import type { Level, User } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

interface FormValues {
  nickname: string
  level_id?: number
}

// S-02 個人資料與分級：改暱稱、自評分級（附各級說明）。
export function S02Profile() {
  const { updateUser } = useAuth()
  const [form] = Form.useForm<FormValues>()
  const [me, setMe] = useState<User | null>(null)
  const [levels, setLevels] = useState<Level[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([getMe(), getLevels()])
      .then(([user, list]) => {
        if (cancelled) return
        setMe(user)
        setLevels([...list].sort((a, b) => a.sort_order - b.sort_order))
      })
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  const save = async (values: FormValues) => {
    setSaving(true)
    try {
      const updated = await updateMe({ nickname: values.nickname.trim(), level_id: values.level_id })
      setMe(updated)
      updateUser({ nickname: updated.nickname })
      message.success('已儲存')
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <PageTitle code="S-02" title="個人資料與分級" />
      <PageState loading={loading} error={error}>
        {me && (
          <>
            <Card size="small" style={{ marginBottom: 12 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="帳號">{me.account}</Descriptions.Item>
                <Descriptions.Item label="信譽分數">
                  <Space>
                    {me.credit_score}
                    <Link to="/me/credit">查看紀錄</Link>
                  </Space>
                </Descriptions.Item>
              </Descriptions>
            </Card>

            {me.level_id === null && (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="你還沒有自評分級，需要先選擇分級才能報名邀約"
              />
            )}

            <Form<FormValues>
              form={form}
              layout="vertical"
              initialValues={{ nickname: me.nickname, level_id: me.level_id ?? undefined }}
              onFinish={save}
            >
              <Form.Item
                label="暱稱"
                name="nickname"
                extra="其他球友在邀約裡只會看到暱稱與分級"
                rules={[
                  { required: true, whitespace: true, message: '請輸入暱稱' },
                  { max: 30, message: '暱稱最多 30 字' },
                ]}
              >
                <Input maxLength={30} showCount />
              </Form.Item>

              <Form.Item label="分級自評" name="level_id" rules={[{ required: true, message: '請選擇分級' }]}>
                {levels.length === 0 ? (
                  <Typography.Text type="secondary">系統還沒有設定分級，請聯絡管理員</Typography.Text>
                ) : (
                  <Radio.Group style={{ width: '100%' }}>
                    <Space direction="vertical" style={{ width: '100%' }}>
                      {levels.map((l) => (
                        <Radio key={l.id} value={l.id}>
                          <Space size={8}>
                            <Typography.Text strong>{l.name}</Typography.Text>
                            {l.description && <Typography.Text type="secondary">{l.description}</Typography.Text>}
                          </Space>
                        </Radio>
                      ))}
                    </Space>
                  </Radio.Group>
                )}
              </Form.Item>

              <Button type="primary" htmlType="submit" block loading={saving}>
                儲存
              </Button>
            </Form>
          </>
        )}
      </PageState>
    </>
  )
}
