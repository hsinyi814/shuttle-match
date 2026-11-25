import { Button, Card, Col, Radio, Row, Space, Tag, Typography } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError } from '../api/errors'
import type { ReserveLocationState, Slot, VenueDetail } from '../api/types'
import { getVenue, getVenueSlots } from '../api/venues'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { addDays, formatDay, taipeiToday } from '../utils/format'

const DAYS = 7 // 可選日期：今天起 7 天

// S-04 球場詳情與時段選擇：看球場資訊、選日期，點時段進入 S-05 預約確認。
export function S04VenueDetail() {
  const { venueId } = useParams()
  const id = Number(venueId)
  const invalid = !Number.isInteger(id) || id <= 0
  const navigate = useNavigate()

  const today = useMemo(() => taipeiToday(), [])
  const dates = useMemo(() => Array.from({ length: DAYS }, (_, i) => addDays(today, i)), [today])
  const [date, setDate] = useState(today)

  const [venue, setVenue] = useState<VenueDetail | null>(null)
  const [venueLoading, setVenueLoading] = useState(!invalid)
  const [venueError, setVenueError] = useState<unknown>(null)

  const [slots, setSlots] = useState<Slot[]>([])
  const [slotsLoading, setSlotsLoading] = useState(!invalid)
  const [slotsError, setSlotsError] = useState<unknown>(null)

  useEffect(() => {
    if (invalid) return
    let cancelled = false
    setVenueLoading(true)
    setVenueError(null)
    getVenue(id)
      .then((v) => !cancelled && setVenue(v))
      .catch((e) => !cancelled && setVenueError(e))
      .finally(() => !cancelled && setVenueLoading(false))
    return () => {
      cancelled = true
    }
  }, [id, invalid])

  useEffect(() => {
    if (invalid) return
    let cancelled = false
    setSlotsLoading(true)
    setSlotsError(null)
    getVenueSlots(id, date)
      .then((list) => !cancelled && setSlots(list))
      .catch((e) => !cancelled && setSlotsError(e))
      .finally(() => !cancelled && setSlotsLoading(false))
    return () => {
      cancelled = true
    }
  }, [id, date, invalid])

  // 依場地編號分組，組內依開始時間排序
  const byCourt = useMemo(() => {
    const groups = new Map<string, Slot[]>()
    ;[...slots]
      .sort((a, b) => a.start_time.localeCompare(b.start_time))
      .forEach((s) => groups.set(s.court_no, [...(groups.get(s.court_no) ?? []), s]))
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [slots])

  const goReserve = (slot: Slot) => {
    if (!venue) return
    const state: ReserveLocationState = { venue: { id: venue.id, name: venue.name }, slot }
    navigate(`/reserve/${slot.id}`, { state })
  }

  const notFound = invalid ? new ApiError(404, { code: 'NOT_FOUND', message: 'NOT_FOUND', details: {} }) : null

  return (
    <>
      <PageTitle code="S-04" title="球場詳情" extra={<Link to="/">返回找球場</Link>} />
      <PageState loading={venueLoading} error={notFound ?? venueError}>
        {venue && (
          <Card size="small" style={{ marginBottom: 16 }}>
            <Typography.Title level={5} style={{ marginTop: 0 }}>
              {venue.name}
            </Typography.Title>
            <Space direction="vertical" size={2} style={{ width: '100%' }}>
              <Typography.Text>{venue.address}</Typography.Text>
              {venue.open_hours && <Typography.Text type="secondary">營業時間 {venue.open_hours}</Typography.Text>}
              {venue.phone && (
                <Typography.Text type="secondary">
                  電話 <a href={`tel:${venue.phone}`}>{venue.phone}</a>
                </Typography.Text>
              )}
              <Space wrap style={{ marginTop: 4 }}>
                {venue.courts.map((c) => (
                  <Tag key={c.id} color={c.status === 'active' ? 'success' : 'default'}>
                    場地 {c.court_no}
                    {c.floor_type ? `・${c.floor_type}` : ''}
                    {c.status === 'closed' ? '（停用）' : ''}
                  </Tag>
                ))}
              </Space>
            </Space>
          </Card>
        )}

        <Typography.Title level={5}>選擇日期</Typography.Title>
        <div style={{ overflowX: 'auto', whiteSpace: 'nowrap', paddingBottom: 8, marginBottom: 8 }}>
          <Radio.Group value={date} onChange={(e) => setDate(e.target.value)} optionType="button" buttonStyle="solid">
            {dates.map((d, i) => (
              <Radio.Button key={d} value={d}>
                {i === 0 ? '今天' : formatDay(d)}
              </Radio.Button>
            ))}
          </Radio.Group>
        </div>

        <Typography.Title level={5}>可預約時段（{formatDay(date)}）</Typography.Title>
        <PageState
          loading={slotsLoading}
          error={slotsError}
          empty={byCourt.length === 0}
          emptyText="這天沒有可預約的時段，請換一天"
        >
          {byCourt.map(([courtNo, list]) => (
            <div key={courtNo} style={{ marginBottom: 16 }}>
              <Typography.Text strong>場地 {courtNo}</Typography.Text>
              <Row gutter={[8, 8]} style={{ marginTop: 8 }}>
                {list.map((s) => (
                  <Col key={s.id} xs={12} sm={8}>
                    <Button block style={{ height: 'auto', padding: '8px 4px' }} onClick={() => goReserve(s)}>
                      <div>
                        {s.start_time}–{s.end_time}
                      </div>
                      <Money value={s.price} strong />
                    </Button>
                  </Col>
                ))}
              </Row>
            </div>
          ))}
        </PageState>
      </PageState>
    </>
  )
}
