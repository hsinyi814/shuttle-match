import { Button, Card, Col, Form, Input, InputNumber, List, Row, Select, Space, Tag, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, errorMessage } from '../api/errors'
import type { Slot, SlotStatus, VenueDetail } from '../api/types'
import { createSlot, deleteSlot, getMyVenues, getVenueSlots, updateSlot } from '../api/venues'
import { ConfirmButton } from '../components/ConfirmButton'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { formatDay, taipeiToday } from '../utils/format'

const SLOT_STATUS: Record<SlotStatus, { label: string; color: string }> = {
  open: { label: '開放', color: 'green' },
  booked: { label: '已預約', color: 'blue' },
  closed: { label: '已關閉', color: 'default' },
}

// 球場方畫面的錯誤提示（docs/04 第 3 章）。共用的 SLOT_TAKEN、SLOT_NOT_OPEN 文字是寫給球友的，不適合這裡；
// 其餘幾個是時段管理才會遇到的碼，只在本頁處理。
const OWNER_MESSAGES: Record<string, string> = {
  SLOT_TAKEN: '這個時段已被預約，不能修改或刪除',
  SLOT_NOT_OPEN: '已關閉的時段不能刪除',
  SLOT_EXISTS: '這個場地在這一天、這個開始時間已經有時段了',
  COURT_CLOSED: '這個場地已關閉，請先到「球場」把場地改回開放',
  HAS_RESERVATION_HISTORY: '這個時段曾有預約紀錄，不能刪除，只能關閉',
}
const ownerError = (e: unknown) => (e instanceof ApiError && OWNER_MESSAGES[e.code]) || errorMessage(e)

// VALIDATION_ERROR 的 details.fields（[{ field, message }]）中，屬於新增表單的欄位
const NEW_SLOT_FIELDS = ['court_id', 'start_time', 'end_time', 'price'] as const
const fieldErrors = (e: unknown) => {
  if (!(e instanceof ApiError) || e.code !== 'VALIDATION_ERROR' || !Array.isArray(e.details.fields)) return []
  return (e.details.fields as { field?: unknown; message?: unknown }[]).flatMap((f) =>
    NEW_SLOT_FIELDS.includes(f.field as (typeof NEW_SLOT_FIELDS)[number]) && typeof f.message === 'string'
      ? [{ name: f.field as (typeof NEW_SLOT_FIELDS)[number], errors: [f.message] }]
      : [],
  )
}

interface NewSlotValues {
  court_id: number
  start_time: string
  end_time: string
  price: number
}

// S-13 時段與價格管理：選球場與日期，列出全部狀態的時段（status=all），新增、調價、開放與關閉、刪除。
export function S13SlotManage() {
  const [venues, setVenues] = useState<VenueDetail[]>([])
  const [venuesLoading, setVenuesLoading] = useState(true)
  const [venuesError, setVenuesError] = useState<unknown>(null)
  const [venueId, setVenueId] = useState<number>()
  const [date, setDate] = useState(taipeiToday())

  const [slots, setSlots] = useState<Slot[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [actingKey, setActingKey] = useState<string | null>(null) // 例如 "46:close"
  const [editing, setEditing] = useState<{ id: number; price: number | null } | null>(null)
  const [creating, setCreating] = useState(false)
  const [form] = Form.useForm<NewSlotValues>()
  const loadSeq = useRef(0)

  useEffect(() => {
    let cancelled = false
    getMyVenues()
      .then((res) => {
        if (cancelled) return
        setVenues(res)
        setVenueId(res[0]?.id)
      })
      .catch((e) => !cancelled && setVenuesError(e))
      .finally(() => !cancelled && setVenuesLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  const venue = venues.find((v) => v.id === venueId)
  const activeCourts = venue?.courts.filter((c) => c.status === 'active') ?? []

  // 目前畫面上的球場與日期；操作後重新載入一律用最新的值，不用按下按鈕當時的值
  const paramsRef = useRef({ venueId, date })
  paramsRef.current = { venueId, date }

  // 載入時段清單，所有載入都走這裡，用序號丟掉舊請求的結果。
  // replace：換球場或日期，顯示轉圈，失敗顯示整頁錯誤。
  // refresh：操作後重新載入，不轉圈，失敗只提示並保留目前清單。
  const loadSlots = useCallback(async (mode: 'replace' | 'refresh') => {
    const seq = ++loadSeq.current
    const isLatest = () => seq === loadSeq.current
    const { venueId: vid, date: d } = paramsRef.current
    if (mode === 'replace') {
      setLoading(true)
      setError(null)
    }
    try {
      const res = vid === undefined ? [] : await getVenueSlots(vid, d, 'all')
      if (isLatest()) {
        setSlots(res)
        setError(null)
      }
    } catch (e) {
      if (!isLatest()) return
      if (mode === 'replace') setError(e)
      else message.error(ownerError(e))
    } finally {
      if (isLatest()) setLoading(false)
    }
  }, [])

  useEffect(() => {
    setEditing(null)
    loadSlots('replace')
  }, [venueId, date, loadSlots])

  // 換球場時，新增表單的場地預設成第一個可用場地（沒有場地時表單不會出現，不用設定）
  const firstCourtId = activeCourts[0]?.id
  useEffect(() => {
    if (firstCourtId !== undefined) form.setFieldValue('court_id', firstCourtId)
  }, [firstCourtId, form])

  const run = async (key: string, action: () => Promise<unknown>, successText: string) => {
    setActingKey(key)
    try {
      await action()
      message.success(successText)
      setEditing(null)
    } catch (e) {
      message.error(ownerError(e))
    }
    await loadSlots('refresh')
    setActingKey(null)
  }

  const submitNew = async (values: NewSlotValues) => {
    setCreating(true)
    try {
      await createSlot(values.court_id, { date, start_time: values.start_time, end_time: values.end_time, price: values.price })
      message.success('已新增時段')
      form.resetFields(['start_time', 'end_time', 'price'])
    } catch (e) {
      const fields = fieldErrors(e)
      // 後端指出是哪一欄錯，就標在那一欄；其他錯誤（或沒有對應欄位的）用提示訊息
      if (fields.length > 0) form.setFields(fields)
      else message.error(ownerError(e))
    }
    await loadSlots('refresh')
    setCreating(false)
  }

  const busy = actingKey !== null || creating

  const renderActions = (s: Slot) => {
    if (s.status === 'booked') return <Typography.Text type="secondary">已預約，不可修改</Typography.Text>

    if (editing?.id === s.id) {
      const valid = editing.price !== null && Number.isInteger(editing.price) && editing.price >= 0
      return (
        <Space wrap>
          <InputNumber
            min={0}
            precision={0}
            value={editing.price}
            onChange={(v) => setEditing({ id: s.id, price: v })}
            addonAfter="元"
            style={{ width: 140 }}
            aria-label="新價格"
          />
          <Button
            type="primary"
            disabled={!valid || busy}
            loading={actingKey === `${s.id}:price`}
            onClick={() => valid && run(`${s.id}:price`, () => updateSlot(s.id, { price: editing.price as number }), '已調整價格')}
          >
            儲存
          </Button>
          <Button onClick={() => setEditing(null)}>取消</Button>
        </Space>
      )
    }

    return (
      <Space wrap>
        {/* 正在調整其他時段的價格時先停用，避免沒存的價格被蓋掉 */}
        <Button disabled={busy || editing !== null} onClick={() => setEditing({ id: s.id, price: s.price })}>
          調價
        </Button>
        {s.status === 'open' ? (
          <Button
            disabled={busy}
            loading={actingKey === `${s.id}:close`}
            onClick={() => run(`${s.id}:close`, () => updateSlot(s.id, { status: 'closed' }), '已關閉時段')}
          >
            關閉
          </Button>
        ) : (
          <Button
            disabled={busy}
            loading={actingKey === `${s.id}:open`}
            onClick={() => run(`${s.id}:open`, () => updateSlot(s.id, { status: 'open' }), '已重新開放')}
          >
            重新開放
          </Button>
        )}
        {s.status === 'open' && (
          <ConfirmButton
            confirmTitle="確定要刪除這個時段嗎？"
            loading={actingKey === `${s.id}:delete`}
            // ConfirmButton 沒有 disabled，處理其他操作時在這裡擋掉
            onConfirm={() => (busy ? undefined : run(`${s.id}:delete`, () => deleteSlot(s.id), '已刪除時段'))}
          >
            刪除
          </ConfirmButton>
        )}
      </Space>
    )
  }

  // 依場地分組，組內依開始時間排序
  const groups = [...new Set(slots.map((s) => s.court_id))]
    .map((courtId) => ({
      courtId,
      courtNo: slots.find((s) => s.court_id === courtId)?.court_no ?? '',
      items: slots.filter((s) => s.court_id === courtId).sort((a, b) => a.start_time.localeCompare(b.start_time)),
    }))
    .sort((a, b) => a.courtNo.localeCompare(b.courtNo, undefined, { numeric: true }))

  return (
    <>
      <PageTitle code="S-13" title="時段與價格管理" />
      <PageState
        loading={venuesLoading}
        error={venuesError}
        empty={venues.length === 0}
        emptyText="你還沒有球場，請先到「球場」新增球場與場地"
      >
        <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
          <Col xs={24} sm={12}>
            <Select
              style={{ width: '100%' }}
              value={venueId}
              onChange={(v: number) => setVenueId(v)}
              options={venues.map((v) => ({ value: v.id, label: v.name }))}
              aria-label="球場"
            />
          </Col>
          <Col xs={24} sm={12}>
            <Input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value || taipeiToday())}
              aria-label="日期"
            />
          </Col>
        </Row>

        <Card size="small" title={`新增 ${formatDay(date)} 的時段`} style={{ marginBottom: 12 }}>
          {activeCourts.length === 0 ? (
            <Typography.Text type="secondary">
              這個球場還沒有可用的場地，請先到<Link to="/owner/venues">「球場」</Link>新增場地
            </Typography.Text>
          ) : (
            <Form<NewSlotValues> form={form} layout="vertical" initialValues={{ court_id: activeCourts[0]?.id }} onFinish={submitNew}>
              <Row gutter={12}>
                <Col xs={24} sm={6}>
                  <Form.Item label="場地" name="court_id" rules={[{ required: true, message: '請選擇場地' }]}>
                    <Select options={activeCourts.map((c) => ({ value: c.id, label: c.court_no }))} />
                  </Form.Item>
                </Col>
                <Col xs={12} sm={6}>
                  <Form.Item label="開始" name="start_time" rules={[{ required: true, message: '請選擇開始時間' }]}>
                    <Input type="time" />
                  </Form.Item>
                </Col>
                <Col xs={12} sm={6}>
                  <Form.Item
                    label="結束"
                    name="end_time"
                    dependencies={['start_time']}
                    rules={[
                      { required: true, message: '請選擇結束時間' },
                      ({ getFieldValue }) => ({
                        validator: (_, value?: string) =>
                          !value || !getFieldValue('start_time') || value > getFieldValue('start_time')
                            ? Promise.resolve()
                            : Promise.reject(new Error('結束需晚於開始')),
                      }),
                    ]}
                  >
                    <Input type="time" />
                  </Form.Item>
                </Col>
                <Col xs={24} sm={6}>
                  <Form.Item label="價格" name="price" rules={[{ required: true, message: '請輸入價格' }]}>
                    <InputNumber min={0} precision={0} addonAfter="元" style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
              </Row>
              <Button type="primary" htmlType="submit" block loading={creating} disabled={actingKey !== null}>
                新增時段
              </Button>
            </Form>
          )}
        </Card>

        <PageState loading={loading} error={error} empty={slots.length === 0} emptyText={`${formatDay(date)} 還沒有時段`}>
          {groups.map((g) => (
            <Card key={g.courtId} size="small" title={`場地 ${g.courtNo}`} style={{ marginBottom: 12 }}>
              <List
                dataSource={g.items}
                renderItem={(s) => (
                  <List.Item>
                    <Space direction="vertical" size={4} style={{ width: '100%' }}>
                      <Space wrap>
                        <Typography.Text strong>
                          {s.start_time}–{s.end_time}
                        </Typography.Text>
                        <Money value={s.price} />
                        <Tag color={SLOT_STATUS[s.status].color}>{SLOT_STATUS[s.status].label}</Tag>
                      </Space>
                      {renderActions(s)}
                    </Space>
                  </List.Item>
                )}
              />
            </Card>
          ))}
        </PageState>
      </PageState>
    </>
  )
}
