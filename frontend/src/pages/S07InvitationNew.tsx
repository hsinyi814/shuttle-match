import { Alert, Button, Card, Col, Form, Input, InputNumber, Row, Select, Space, Typography, message } from 'antd'
import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { getLevels } from '../api/auth'
import { ApiError, errorMessage } from '../api/errors'
import { createInvitation } from '../api/invitations'
import { getReservation } from '../api/reservations'
import type { Level, Reservation } from '../api/types'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { SlotTime } from '../components/SlotTime'
import { formatDateTime } from '../utils/format'

const SETTLE_BEFORE_MS = 2 * 3600 * 1000 // 結算時間為開打前 2 小時（BR-06）
const STALE_CODES = ['INVITATION_EXISTS', 'RESERVATION_NOT_ACTIVE', 'INVITATION_TOO_LATE']

interface FormValues {
  title: string
  max_players: number
  min_level_id: number
  max_level_id: number
}

// S-07 發起邀約：從 S-06 進來，網址帶 ?reservation_id=<預約 id>。
export function S07InvitationNew() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const reservationId = Number(searchParams.get('reservation_id'))
  const validId = Number.isInteger(reservationId) && reservationId > 0

  const [form] = Form.useForm<FormValues>()
  const [reservation, setReservation] = useState<Reservation | null>(null)
  const [levels, setLevels] = useState<Level[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [submitting, setSubmitting] = useState(false)
  const maxPlayers = Form.useWatch('max_players', form)

  useEffect(() => {
    setReservation(null)
    setError(null)
    if (!validId) {
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    Promise.all([getReservation(reservationId), getLevels()])
      .then(([r, l]) => {
        if (cancelled) return
        setReservation(r)
        setLevels([...l].sort((a, b) => a.sort_order - b.sort_order))
      })
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [reservationId, validId])

  const backToMyReservations = (
    <Button onClick={() => navigate('/me/reservations')}>回我的預約</Button>
  )

  // 預約不能發起邀約的原因；null 表示可以發起
  const blockedReason = (r: Reservation): string | null => {
    if (r.status !== 'active') return '這筆預約已不是有效狀態，不能發起邀約'
    if (r.invitation_id !== null) return '這筆預約已經發起過邀約，一筆預約只能發起一次'
    return null
  }

  const sortOrderOf = (levelId: number) => levels.find((l) => l.id === levelId)?.sort_order ?? 0

  const submit = async (values: FormValues) => {
    setSubmitting(true)
    try {
      const created = await createInvitation({ reservation_id: reservationId, ...values, title: values.title.trim() })
      message.success('已發起邀約')
      navigate(`/invitations/${created.id}`)
    } catch (e) {
      message.error(errorMessage(e))
      // 這些錯誤表示預約已不能發起邀約：重新取得預約，畫面改成對應的提示，不讓使用者一直重送
      if (e instanceof ApiError && STALE_CODES.includes(e.code)) {
        getReservation(reservationId)
          .then(setReservation)
          .catch(() => {})
      }
    } finally {
      setSubmitting(false)
    }
  }

  const renderForm = (r: Reservation) => {
    const reason = blockedReason(r)
    if (reason) {
      return <Alert type="warning" showIcon message={reason} action={backToMyReservations} />
    }

    if (levels.length === 0) {
      return <Alert type="warning" showIcon message="系統還沒有設定分級，暫時無法發起邀約，請聯絡管理員" action={backToMyReservations} />
    }

    // start_time 依 docs/04 是 HH:MM；只取前 5 碼，避免帶秒數時算出無效日期
    const startAt = new Date(`${r.slot.date}T${r.slot.start_time.slice(0, 5)}:00+08:00`).getTime()
    const settleAt = new Date(startAt - SETTLE_BEFORE_MS)
    const tooLate = settleAt.getTime() <= Date.now()
    const players = Number.isInteger(maxPlayers) && maxPlayers >= 2 && maxPlayers <= 20 ? maxPlayers : null

    return (
      <>
        <Card size="small" style={{ marginBottom: 12 }}>
          <Space direction="vertical" size={4} style={{ width: '100%' }}>
            <Space wrap>
              <Typography.Text strong>{r.slot.venue.name}</Typography.Text>
              <Typography.Text type="secondary">場地 {r.slot.court_no}</Typography.Text>
            </Space>
            <SlotTime date={r.slot.date} start_time={r.slot.start_time} end_time={r.slot.end_time} />
            <span>
              場地總費用 <Money value={r.total_fee} strong />
            </span>
            <Typography.Text>結算時間：{formatDateTime(settleAt.toISOString())}（開打前 2 小時，之後鎖定人數與金額）</Typography.Text>
          </Space>
        </Card>

        {tooLate && (
          <Alert type="warning" showIcon style={{ marginBottom: 12 }} message="已過結算時間，無法發起邀約" action={backToMyReservations} />
        )}

        <Form<FormValues>
          form={form}
          layout="vertical"
          disabled={tooLate}
          initialValues={{
            max_players: 8,
            min_level_id: levels[0]?.id,
            max_level_id: levels[levels.length - 1]?.id,
          }}
          onFinish={submit}
        >
          <Form.Item
            label="邀約名稱"
            name="title"
            rules={[
              { required: true, whitespace: true, message: '請輸入邀約名稱' },
              { max: 50, message: '名稱最多 50 字' },
            ]}
          >
            <Input placeholder="例如：週五晚間零打" maxLength={50} showCount />
          </Form.Item>
          <Form.Item
            label="人數上限（含你自己）"
            name="max_players"
            rules={[
              { required: true, message: '請輸入人數上限' },
              { type: 'integer', min: 2, max: 20, message: '人數上限為 2 到 20 人' },
            ]}
          >
            <InputNumber min={2} max={20} precision={0} style={{ width: '100%' }} addonAfter="人" />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item label="分級下限" name="min_level_id" rules={[{ required: true, message: '請選擇分級下限' }]}>
                <Select options={levels.map((l) => ({ value: l.id, label: l.name }))} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                label="分級上限"
                name="max_level_id"
                dependencies={['min_level_id']}
                rules={[
                  { required: true, message: '請選擇分級上限' },
                  ({ getFieldValue }) => ({
                    validator: (_, value?: number) =>
                      value === undefined || sortOrderOf(getFieldValue('min_level_id')) <= sortOrderOf(value)
                        ? Promise.resolve()
                        : Promise.reject(new Error('上限不能低於下限')),
                  }),
                ]}
              >
                <Select options={levels.map((l) => ({ value: l.id, label: l.name }))} />
              </Form.Item>
            </Col>
          </Row>

          <Card size="small" style={{ marginBottom: 16 }}>
            <Space direction="vertical" size={2}>
              <Typography.Text type="secondary">預估每人應付（無條件進位到整數元）</Typography.Text>
              <span>
                目前只有你：<Money value={r.total_fee} strong />
              </span>
              <span>
                {players ? (
                  <>
                    滿 {players} 人時：<Money value={Math.ceil(r.total_fee / players)} strong />
                  </>
                ) : (
                  '輸入人數上限後顯示滿員時的金額'
                )}
              </span>
            </Space>
          </Card>

          <Button type="primary" htmlType="submit" block loading={submitting}>
            發起邀約
          </Button>
        </Form>
      </>
    )
  }

  return (
    <>
      <PageTitle code="S-07" title="發起邀約" />
      {!validId ? (
        <Alert type="warning" showIcon message="缺少預約資料，請從「我的預約」選擇要發起邀約的預約" action={backToMyReservations} />
      ) : (
        <PageState loading={loading} error={error}>
          {reservation && renderForm(reservation)}
        </PageState>
      )}
      {Boolean(error) && (
        <div style={{ marginTop: 12 }}>{backToMyReservations}</div>
      )}
    </>
  )
}
