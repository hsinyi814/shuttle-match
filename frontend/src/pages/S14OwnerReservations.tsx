import { Button, Col, DatePicker, Row, Select, Space, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage } from '../api/errors'
import { confirmReservationAttendance, getOwnerReservations, setReservationPayStatus } from '../api/reservations'
import type { AttendanceResult, Reservation, ReservationStatus, VenueDetail } from '../api/types'
import { getMyVenues } from '../api/venues'
import { ConfirmButton } from '../components/ConfirmButton'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { ReservationCard } from '../components/ReservationCard'
import { RESERVATION_STATUS_LABEL } from '../utils/format'

const STATUS_OPTIONS = (Object.keys(RESERVATION_STATUS_LABEL) as ReservationStatus[]).map((s) => ({
  value: s,
  label: RESERVATION_STATUS_LABEL[s],
}))

// 開打時間（slot 的日期與開始時間以 Asia/Taipei 解讀，BR-15）
const startAtOf = (r: Reservation) => new Date(`${r.slot.date}T${r.slot.start_time.slice(0, 5)}:00+08:00`).getTime()

// S-14 球場方預約清單：依球場、日期、狀態篩選；確認預約者到場或未到（BR-10），更新付款狀態。
export function S14OwnerReservations() {
  const [venueId, setVenueId] = useState<number>()
  const [date, setDate] = useState<string>()
  const [status, setStatus] = useState<ReservationStatus>()

  const [venues, setVenues] = useState<VenueDetail[]>([])
  const [venuesLoading, setVenuesLoading] = useState(true)
  const [items, setItems] = useState<Reservation[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [actingKey, setActingKey] = useState<string | null>(null) // 例如 "18:pay"，同時只處理一個操作
  // 每次載入清單都換序號；較舊的請求晚回來時丟掉，避免蓋掉新篩選的結果
  const loadSeq = useRef(0)
  // 每分鐘重新繪製一次，停在頁面上跨過開打時間時，到場確認按鈕會自己出現
  const [, setTick] = useState(0)
  useEffect(() => {
    const timer = window.setInterval(() => setTick((t) => t + 1), 60_000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    let cancelled = false
    getMyVenues()
      .then((res) => !cancelled && setVenues(res))
      .catch((e) => !cancelled && message.error(errorMessage(e)))
      .finally(() => !cancelled && setVenuesLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  const fetchList = useCallback(
    () => getOwnerReservations({ venue_id: venueId, date, status }),
    [venueId, date, status],
  )

  useEffect(() => {
    const seq = ++loadSeq.current
    const isLatest = () => seq === loadSeq.current
    setLoading(true)
    setError(null)
    fetchList()
      .then((res) => {
        if (!isLatest()) return
        setItems(res.items)
        setTotal(res.total)
      })
      .catch((e) => isLatest() && setError(e))
      .finally(() => isLatest() && setLoading(false))
  }, [fetchList])

  // 操作完不論成功或失敗都重新載入（保留篩選）；重新載入失敗改顯示整頁錯誤
  const run = async (key: string, action: () => Promise<string>) => {
    setActingKey(key)
    try {
      message.success(await action())
    } catch (e) {
      message.error(errorMessage(e))
    }
    const seq = ++loadSeq.current
    try {
      const res = await fetchList()
      if (seq === loadSeq.current) {
        setItems(res.items)
        setTotal(res.total)
      }
    } catch (e) {
      if (seq === loadSeq.current) setError(e)
    } finally {
      setActingKey(null)
    }
  }

  const togglePay = (r: Reservation) =>
    run(`${r.id}:pay`, async () => {
      await setReservationPayStatus(r.id, r.pay_status === 'paid' ? 'unpaid' : 'paid')
      return '已更新付款狀態'
    })

  const attendance = (r: Reservation, result: AttendanceResult) =>
    run(`${r.id}:${result}`, async () => {
      const res = await confirmReservationAttendance(r.id, result)
      if (result === 'attended') return '已確認到場'
      return res.penalty ? `已記為未到，預約者信譽扣 ${res.penalty.points} 分` : '已記為未到'
    })

  const actionsOf = (r: Reservation) => {
    if (r.status === 'cancelled') return null
    const busy = actingKey !== null
    const started = startAtOf(r) <= Date.now()
    return (
      <Space wrap>
        <Button loading={actingKey === `${r.id}:pay`} disabled={busy} onClick={() => togglePay(r)}>
          {r.pay_status === 'paid' ? '改回未付款' : '標記已付款'}
        </Button>
        {r.status === 'active' &&
          (started ? (
            <>
              <Button loading={actingKey === `${r.id}:attended`} disabled={busy} onClick={() => attendance(r, 'attended')}>
                已到場
              </Button>
              <ConfirmButton
                confirmTitle="確定記為未到嗎？預約者會被扣信譽分"
                loading={actingKey === `${r.id}:no_show`}
                // ConfirmButton 沒有 disabled，處理其他操作時在這裡擋掉
                onConfirm={() => (busy ? undefined : attendance(r, 'no_show'))}
              >
                未到
              </ConfirmButton>
            </>
          ) : (
            <Typography.Text type="secondary">開打後可確認到場</Typography.Text>
          ))}
      </Space>
    )
  }

  return (
    <>
      <PageTitle code="S-14" title="球場方預約清單" />
      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        <Col xs={24} sm={8}>
          <Select
            placeholder="全部球場"
            allowClear
            loading={venuesLoading}
            style={{ width: '100%' }}
            value={venueId}
            onChange={(value?: number) => setVenueId(value)}
            options={venues.map((v) => ({ value: v.id, label: v.name }))}
          />
        </Col>
        <Col xs={24} sm={8}>
          <DatePicker
            placeholder="全部日期"
            inputReadOnly
            style={{ width: '100%' }}
            onChange={(value) => setDate(value ? value.format('YYYY-MM-DD') : undefined)}
          />
        </Col>
        <Col xs={24} sm={8}>
          <Select
            placeholder="全部狀態"
            allowClear
            style={{ width: '100%' }}
            value={status}
            onChange={(value?: ReservationStatus) => setStatus(value)}
            options={STATUS_OPTIONS}
          />
        </Col>
      </Row>
      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="目前沒有符合條件的預約">
        {items.map((r) => (
          <ReservationCard key={r.id} reservation={r} actions={actionsOf(r)} />
        ))}
        {total > items.length && (
          <Typography.Text type="secondary">
            共 {total} 筆，目前顯示前 {items.length} 筆，請用篩選縮小範圍
          </Typography.Text>
        )}
      </PageState>
    </>
  )
}
