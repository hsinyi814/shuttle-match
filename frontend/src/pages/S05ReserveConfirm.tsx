import { Alert, Button, Card, Descriptions, Space, message } from 'antd'
import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import { errorMessage } from '../api/errors'
import { createReservation } from '../api/reservations'
import type { ReserveLocationState } from '../api/types'
import { Money } from '../components/Money'
import { PageTitle } from '../components/PageTitle'
import { formatDay } from '../utils/format'

// S-05 預約確認：顯示將預約的時段與費用，確認後呼叫 POST /reservations。
// 時段資料由 S-04 透過路由 state 帶過來（docs/04 沒有「用 id 查單一時段」的端點）。
export function S05ReserveConfirm() {
  const { slotId } = useParams()
  const state = useLocation().state as ReserveLocationState | null
  const navigate = useNavigate()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [taken, setTaken] = useState(false)

  const lost = !state || String(state.slot.id) !== slotId
  useEffect(() => {
    if (lost) message.info('請重新選擇時段')
  }, [lost])

  // 重新整理或直接輸入網址時 state 會消失，也不能拿別的時段的資料來預約：回球場列表重選
  if (lost || !state) {
    return <Navigate to={state ? `/venues/${state.venue.id}` : '/'} replace />
  }

  const { venue, slot } = state

  const submit = async () => {
    setSubmitting(true)
    setError(null)
    try {
      await createReservation(slot.id)
      message.success('預約成功')
      navigate('/me/reservations', { replace: true })
    } catch (e) {
      setError(e)
      setTaken((e as { code?: string }).code === 'SLOT_TAKEN')
      setSubmitting(false)
    }
  }

  return (
    <>
      <PageTitle code="S-05" title="預約確認" extra={<Link to={`/venues/${venue.id}`}>返回選時段</Link>} />
      <Card size="small" style={{ marginBottom: 16 }}>
        <Descriptions column={1} size="small">
          <Descriptions.Item label="球場">{venue.name}</Descriptions.Item>
          <Descriptions.Item label="日期">{formatDay(slot.date)}</Descriptions.Item>
          <Descriptions.Item label="時段">
            {slot.start_time}–{slot.end_time}
          </Descriptions.Item>
          <Descriptions.Item label="場地">{slot.court_no}</Descriptions.Item>
          <Descriptions.Item label="場地總費用">
            <Money value={slot.price} strong />
          </Descriptions.Item>
        </Descriptions>
      </Card>

      {error != null && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message={errorMessage(error)}
          action={taken ? <Link to={`/venues/${venue.id}`}>重新選擇</Link> : undefined}
        />
      )}

      <Space>
        <Button type="primary" loading={submitting} disabled={taken} onClick={submit}>
          確認預約
        </Button>
        <Button disabled={submitting} onClick={() => navigate(`/venues/${venue.id}`)}>
          返回
        </Button>
      </Space>
    </>
  )
}
