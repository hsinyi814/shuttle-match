import { Button, Card, Col, Form, Input, InputNumber, List, Pagination, Row, Select, Space, Tag, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { adjustCredit, listUsers, setUserStatus } from '../api/admin'
import { ApiError, errorMessage } from '../api/errors'
import type { Role, User, UserStatus } from '../api/types'
import { ConfirmButton } from '../components/ConfirmButton'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

const ROLE_LABEL: Record<Role, string> = { player: '球友', venue_owner: '球場方', admin: '管理員' }
const STATUS_LABEL: Record<UserStatus, { text: string; color: string }> = {
  active: { text: '正常', color: 'green' },
  pending: { text: '待審核', color: 'gold' },
  suspended: { text: '已停權', color: 'red' },
}

interface AdjustValues {
  delta: number
  reason: string
}

// VALIDATION_ERROR 的 details.fields（[{ field, message }]）中，屬於調整信譽表單的欄位
const fieldErrors = (e: unknown) => {
  if (!(e instanceof ApiError) || e.code !== 'VALIDATION_ERROR' || !Array.isArray(e.details.fields)) return []
  return (e.details.fields as { field?: unknown; message?: unknown }[]).flatMap((f) =>
    (f.field === 'delta' || f.field === 'reason') && typeof f.message === 'string'
      ? [{ name: f.field as keyof AdjustValues, errors: [f.message] }]
      : [],
  )
}

// S-16 使用者與信譽管理：搜尋使用者、調整信譽（admin_adjust）、停權與解除停權（UC-15、UC-17、BR-14）。
export function S16UserManage() {
  const [keyword, setKeyword] = useState('')
  const [q, setQ] = useState<string>()
  const [role, setRole] = useState<Role>()
  const [status, setStatus] = useState<UserStatus>()
  const [page, setPage] = useState(1)

  const [items, setItems] = useState<User[]>([])
  const [total, setTotal] = useState(0)
  const [pageSize, setPageSize] = useState(20)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [actingKey, setActingKey] = useState<string | null>(null) // 例如 "7:suspend"
  const [adjustingId, setAdjustingId] = useState<number | null>(null)
  const [form] = Form.useForm<AdjustValues>()
  const loadSeq = useRef(0)

  // 目前畫面上的篩選與頁數；操作後重新載入一律用最新的值
  const paramsRef = useRef({ q, role, status, page })
  paramsRef.current = { q, role, status, page }

  // replace：換篩選或換頁，失敗顯示整頁錯誤；refresh：操作後重新載入，失敗只提示並保留清單
  const load = useCallback(async (mode: 'replace' | 'refresh') => {
    const seq = ++loadSeq.current
    const params = paramsRef.current
    if (mode === 'replace') {
      setLoading(true)
      setError(null)
    }
    try {
      const res = await listUsers(params)
      if (seq !== loadSeq.current) return
      const lastPage = Math.max(1, Math.ceil(res.total / res.page_size))
      if (res.items.length === 0 && params.page > lastPage) {
        setPage(lastPage)
        return
      }
      setItems(res.items)
      setTotal(res.total)
      setPageSize(res.page_size)
      setError(null)
    } catch (e) {
      if (seq !== loadSeq.current) return
      if (mode === 'replace') setError(e)
      else message.error(errorMessage(e))
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    setAdjustingId(null)
    load('replace')
  }, [q, role, status, page, load])

  const replaceUser = (u: User) => setItems((prev) => prev.map((x) => (x.id === u.id ? u : x)))

  const changeStatus = async (u: User, next: 'active' | 'suspended') => {
    const key = `${u.id}:${next}`
    setActingKey(key)
    try {
      replaceUser(await setUserStatus(u.id, next))
      message.success(next === 'suspended' ? `已停權 ${u.nickname}` : `已解除 ${u.nickname} 的停權`)
    } catch (e) {
      message.error(errorMessage(e))
    }
    // 依狀態篩選時，改完的帳號可能已不符合條件
    await load('refresh')
    setActingKey(null)
  }

  const startAdjust = (u: User) => {
    form.resetFields()
    setAdjustingId(u.id)
  }

  const submitAdjust = async (u: User, values: AdjustValues) => {
    setActingKey(`${u.id}:adjust`)
    try {
      const updated = await adjustCredit(u.id, values.delta, values.reason.trim())
      replaceUser(updated)
      message.success(`已調整 ${u.nickname} 的信譽，目前 ${updated.credit_score} 分`)
      setAdjustingId(null)
    } catch (e) {
      const fields = fieldErrors(e)
      if (fields.length > 0) form.setFields(fields)
      else message.error(errorMessage(e))
    } finally {
      setActingKey(null)
    }
  }

  const busy = actingKey !== null

  const renderActions = (u: User) => {
    // 管理員帳號不提供操作，避免把自己或其他管理員停權
    if (u.role === 'admin') return null
    if (u.status === 'pending') return <Typography.Text type="secondary">待審核，請到「審核」處理</Typography.Text>

    if (adjustingId === u.id) {
      return (
        <Form<AdjustValues> form={form} layout="vertical" onFinish={(v) => submitAdjust(u, v)} style={{ width: '100%' }}>
          <Form.Item
            label="調整值（正數加分、負數扣分）"
            name="delta"
            rules={[
              { required: true, message: '請輸入調整值' },
              { validator: (_, v?: number) => (v === undefined || v === null || v !== 0 ? Promise.resolve() : Promise.reject(new Error('調整值不能是 0'))) },
            ]}
          >
            <InputNumber precision={0} addonAfter="分" style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item
            label="原因"
            name="reason"
            rules={[
              { required: true, whitespace: true, message: '請輸入原因' },
              { max: 200, message: '原因最多 200 字' },
            ]}
          >
            <Input.TextArea autoSize={{ minRows: 2 }} maxLength={200} showCount placeholder="例如：申訴成功、多次爽約" />
          </Form.Item>
          <Space>
            <Button type="primary" htmlType="submit" loading={actingKey === `${u.id}:adjust`} disabled={busy && actingKey !== `${u.id}:adjust`}>
              送出
            </Button>
            <Button onClick={() => setAdjustingId(null)} disabled={actingKey === `${u.id}:adjust`}>
              取消
            </Button>
          </Space>
        </Form>
      )
    }

    return (
      <Space wrap>
        {/* 正在調整別人的信譽時先停用，避免沒送出的內容被蓋掉 */}
        <Button disabled={busy || adjustingId !== null} onClick={() => startAdjust(u)}>
          調整信譽
        </Button>
        {u.status === 'active' ? (
          <ConfirmButton
            confirmTitle={`確定要停權 ${u.nickname} 嗎？停權後不能登入、預約或報名`}
            loading={actingKey === `${u.id}:suspended`}
            // ConfirmButton 沒有 disabled，處理其他操作時在這裡擋掉
            onConfirm={() => (busy ? undefined : changeStatus(u, 'suspended'))}
          >
            停權
          </ConfirmButton>
        ) : (
          <Button loading={actingKey === `${u.id}:active`} disabled={busy} onClick={() => changeStatus(u, 'active')}>
            解除停權
          </Button>
        )}
      </Space>
    )
  }

  return (
    <>
      <PageTitle code="S-16" title="使用者與信譽管理" />
      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        <Col xs={24} sm={10}>
          <Input.Search
            placeholder="帳號或暱稱"
            allowClear
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onSearch={(value) => {
              setQ(value.trim() || undefined)
              setPage(1)
            }}
            aria-label="搜尋帳號或暱稱"
          />
        </Col>
        <Col xs={12} sm={7}>
          <Select
            placeholder="全部角色"
            allowClear
            style={{ width: '100%' }}
            value={role}
            onChange={(v?: Role) => {
              setRole(v)
              setPage(1)
            }}
            options={(Object.keys(ROLE_LABEL) as Role[]).map((r) => ({ value: r, label: ROLE_LABEL[r] }))}
            aria-label="角色"
          />
        </Col>
        <Col xs={12} sm={7}>
          <Select
            placeholder="全部狀態"
            allowClear
            style={{ width: '100%' }}
            value={status}
            onChange={(v?: UserStatus) => {
              setStatus(v)
              setPage(1)
            }}
            options={(Object.keys(STATUS_LABEL) as UserStatus[]).map((s) => ({ value: s, label: STATUS_LABEL[s].text }))}
            aria-label="狀態"
          />
        </Col>
      </Row>

      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="沒有符合條件的使用者">
        <Card size="small">
          <List
            dataSource={items}
            renderItem={(u) => (
              <List.Item>
                <Space direction="vertical" size={6} style={{ width: '100%' }}>
                  <Space wrap>
                    <Typography.Text strong>{u.nickname}</Typography.Text>
                    <Typography.Text type="secondary">{u.account}</Typography.Text>
                    <Tag>{ROLE_LABEL[u.role]}</Tag>
                    <Tag color={STATUS_LABEL[u.status].color}>{STATUS_LABEL[u.status].text}</Tag>
                  </Space>
                  <Typography.Text>信譽 {u.credit_score} 分</Typography.Text>
                  {renderActions(u)}
                </Space>
              </List.Item>
            )}
          />
        </Card>
        {total > pageSize && (
          <Space direction="vertical" align="center" style={{ width: '100%', marginTop: 12 }}>
            <Pagination
              simple
              current={page}
              pageSize={pageSize}
              total={total}
              showSizeChanger={false}
              onChange={(next) => {
                setPage(next)
                window.scrollTo({ top: 0 })
              }}
            />
            <Typography.Text type="secondary">共 {total} 筆</Typography.Text>
          </Space>
        )}
      </PageState>
    </>
  )
}
