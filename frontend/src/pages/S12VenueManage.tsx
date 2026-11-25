import { Button, Card, Form, Input, InputNumber, List, Modal, Space, Switch, Tag, Typography, message } from 'antd'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/errors'
import type { Court, CourtInput, VenueDetail, VenueInput } from '../api/types'
import { createCourt, createVenue, getMyVenues, updateCourt, updateVenue } from '../api/venues'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

// 空字串視為沒填，送 null（docs/04：open_hours、phone 可空）
const blankToNull = (v?: string) => (v && v.trim() ? v.trim() : null)

interface VenueFormValues {
  name: string
  address: string
  latitude: number
  longitude: number
  open_hours?: string
  phone?: string
}

interface CourtFormValues {
  court_no: string
  floor_type?: string
  active: boolean
}

// 新增或修改球場的表單視窗。每次開啟都會重建表單，所以初始值一定是目前這筆資料。
function VenueModal({
  venue,
  open,
  onClose,
  onSaved,
}: {
  venue: VenueDetail | null // null 表示新增
  open: boolean
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [form] = Form.useForm<VenueFormValues>()
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const v = await form.validateFields().catch(() => null)
    if (!v) return
    const body: VenueInput = {
      name: v.name.trim(),
      address: v.address.trim(),
      latitude: v.latitude,
      longitude: v.longitude,
      open_hours: blankToNull(v.open_hours),
      phone: blankToNull(v.phone),
    }
    setSaving(true)
    try {
      if (venue) await updateVenue(venue.id, body)
      else await createVenue(body)
      message.success(venue ? '已更新球場' : '已新增球場')
      onClose()
      await onSaved()
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title={venue ? '修改球場' : '新增球場'}
      open={open}
      onCancel={onClose}
      onOk={submit}
      okText="儲存"
      cancelText="取消"
      confirmLoading={saving}
      destroyOnClose
    >
      <Form<VenueFormValues>
        form={form}
        layout="vertical"
        preserve={false}
        initialValues={{
          name: venue?.name,
          address: venue?.address,
          latitude: venue?.latitude,
          longitude: venue?.longitude,
          open_hours: venue?.open_hours ?? undefined,
          phone: venue?.phone ?? undefined,
        }}
      >
        <Form.Item label="球場名稱" name="name" rules={[{ required: true, whitespace: true, message: '請輸入球場名稱' }]}>
          <Input maxLength={100} />
        </Form.Item>
        <Form.Item label="地址" name="address" rules={[{ required: true, whitespace: true, message: '請輸入地址' }]}>
          <Input maxLength={200} />
        </Form.Item>
        <Space style={{ width: '100%' }} size={12} align="start">
          <Form.Item
            label="緯度"
            name="latitude"
            rules={[
              { required: true, message: '請輸入緯度' },
              { type: 'number', min: -90, max: 90, message: '緯度為 -90 到 90' },
            ]}
          >
            <InputNumber step={0.0001} style={{ width: 150 }} placeholder="24.9676" />
          </Form.Item>
          <Form.Item
            label="經度"
            name="longitude"
            rules={[
              { required: true, message: '請輸入經度' },
              { type: 'number', min: -180, max: 180, message: '經度為 -180 到 180' },
            ]}
          >
            <InputNumber step={0.0001} style={{ width: 150 }} placeholder="121.1945" />
          </Form.Item>
        </Space>
        <Form.Item label="營業時間（選填）" name="open_hours">
          <Input maxLength={100} placeholder="例如 08:00-22:00" />
        </Form.Item>
        <Form.Item label="電話（選填）" name="phone">
          <Input maxLength={30} />
        </Form.Item>
      </Form>
    </Modal>
  )
}

// 新增或修改場地的表單視窗
function CourtModal({
  venue,
  court,
  open,
  onClose,
  onSaved,
}: {
  venue: VenueDetail | null // 要新增或修改場地的球場
  court: Court | null // null 表示新增
  open: boolean
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [form] = Form.useForm<CourtFormValues>()
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const v = await form.validateFields().catch(() => null)
    if (!v || !venue) return
    const body: CourtInput = {
      court_no: v.court_no.trim(),
      floor_type: blankToNull(v.floor_type),
      status: v.active ? 'active' : 'closed',
    }
    setSaving(true)
    try {
      if (court) await updateCourt(court.id, body)
      else await createCourt(venue.id, body)
      message.success(court ? '已更新場地' : '已新增場地')
      onClose()
      await onSaved()
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  // 同一個球場內場地編號不能重複（改自己時不算）
  const duplicated = (no: string) =>
    (venue?.courts ?? []).some((c) => c.id !== court?.id && c.court_no === no.trim())

  return (
    <Modal
      title={court ? `修改場地 ${court.court_no}` : `新增場地（${venue?.name ?? ''}）`}
      open={open}
      onCancel={onClose}
      onOk={submit}
      okText="儲存"
      cancelText="取消"
      confirmLoading={saving}
      destroyOnClose
    >
      <Form<CourtFormValues>
        form={form}
        layout="vertical"
        preserve={false}
        initialValues={{
          court_no: court?.court_no,
          floor_type: court?.floor_type ?? undefined,
          active: court ? court.status === 'active' : true,
        }}
      >
        <Form.Item
          label="場地編號"
          name="court_no"
          rules={[
            { required: true, whitespace: true, message: '請輸入場地編號' },
            { validator: (_, value?: string) => (value && duplicated(value) ? Promise.reject(new Error('這個球場已有相同編號的場地')) : Promise.resolve()) },
          ]}
        >
          <Input maxLength={20} placeholder="例如 A1" />
        </Form.Item>
        <Form.Item label="地板類型（選填）" name="floor_type">
          <Input maxLength={50} placeholder="例如 PU、木地板" />
        </Form.Item>
        <Form.Item label="啟用中" name="active" valuePropName="checked" extra="停用後，S-13 不能再為這個場地新增時段">
          <Switch />
        </Form.Item>
      </Form>
    </Modal>
  )
}

// S-12 球場與場地管理：球場方新增、修改自己的球場與場地。
export function S12VenueManage() {
  const [venues, setVenues] = useState<VenueDetail[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  const [venueModal, setVenueModal] = useState<{ venue: VenueDetail | null } | null>(null)
  const [courtModal, setCourtModal] = useState<{ venue: VenueDetail; court: Court | null } | null>(null)

  const load = useCallback(async () => {
    try {
      setVenues(await getMyVenues())
      setError(null)
    } catch (e) {
      setError(e)
    }
  }, [])

  useEffect(() => {
    load().finally(() => setLoading(false))
  }, [load])

  return (
    <>
      <PageTitle
        code="S-12"
        title="球場與場地管理"
        extra={
          <Space>
            <Link to="/owner/slots">管理時段</Link>
            <Button type="primary" onClick={() => setVenueModal({ venue: null })}>
              新增球場
            </Button>
          </Space>
        }
      />
      <PageState loading={loading} error={error} empty={venues.length === 0} emptyText="你還沒有球場，點右上角「新增球場」開始">
        {venues.map((v) => (
          <Card
            key={v.id}
            size="small"
            style={{ marginBottom: 12 }}
            title={v.name}
            extra={
              <Button size="small" onClick={() => setVenueModal({ venue: v })}>
                修改
              </Button>
            }
          >
            <Space direction="vertical" size={2} style={{ width: '100%', marginBottom: 8 }}>
              <Typography.Text>{v.address}</Typography.Text>
              {v.open_hours && <Typography.Text type="secondary">營業時間 {v.open_hours}</Typography.Text>}
              {v.phone && <Typography.Text type="secondary">電話 {v.phone}</Typography.Text>}
              <Typography.Text type="secondary">
                座標 {v.latitude}, {v.longitude}
              </Typography.Text>
            </Space>
            <List
              size="small"
              header={
                <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                  <Typography.Text strong>場地（{v.courts.length}）</Typography.Text>
                  <Button size="small" onClick={() => setCourtModal({ venue: v, court: null })}>
                    新增場地
                  </Button>
                </Space>
              }
              dataSource={v.courts}
              locale={{ emptyText: '還沒有場地，請先新增場地才能上架時段' }}
              renderItem={(c) => (
                <List.Item actions={[<Button key="edit" size="small" onClick={() => setCourtModal({ venue: v, court: c })}>修改</Button>]}>
                  <Space wrap>
                    <Typography.Text>場地 {c.court_no}</Typography.Text>
                    {c.floor_type && <Typography.Text type="secondary">{c.floor_type}</Typography.Text>}
                    <Tag color={c.status === 'active' ? 'green' : 'default'}>{c.status === 'active' ? '啟用' : '停用'}</Tag>
                  </Space>
                </List.Item>
              )}
            />
          </Card>
        ))}
      </PageState>

      <VenueModal
        venue={venueModal?.venue ?? null}
        open={venueModal !== null}
        onClose={() => setVenueModal(null)}
        onSaved={load}
      />
      <CourtModal
        venue={courtModal?.venue ?? null}
        court={courtModal?.court ?? null}
        open={courtModal !== null}
        onClose={() => setCourtModal(null)}
        onSaved={load}
      />
    </>
  )
}
