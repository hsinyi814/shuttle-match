import { Card, Space, Tag, Typography } from 'antd'
import type { ReactNode } from 'react'
import type { Reservation } from '../api/types'
import { PAY_STATUS_LABEL, RESERVATION_STATUS_LABEL } from '../utils/format'
import { Money } from './Money'
import { SlotTime } from './SlotTime'

interface Props {
  reservation: Reservation
  actions?: ReactNode // 例如取消、發起邀約按鈕
}

/** 預約卡片，S-06 我的預約、S-14 球場方預約清單共用。 */
export function ReservationCard({ reservation: r, actions }: Props) {
  return (
    <Card size="small" style={{ marginBottom: 12 }}>
      <Space direction="vertical" size={4} style={{ width: '100%' }}>
        <Space>
          <Typography.Text strong>{r.slot.venue.name}</Typography.Text>
          <Typography.Text type="secondary">場地 {r.slot.court_no}</Typography.Text>
        </Space>
        <SlotTime date={r.slot.date} start_time={r.slot.start_time} end_time={r.slot.end_time} />
        <Space>
          <Money value={r.total_fee} strong />
          <Tag>{RESERVATION_STATUS_LABEL[r.status]}</Tag>
          <Tag color={r.pay_status === 'paid' ? 'green' : 'orange'}>{PAY_STATUS_LABEL[r.pay_status]}</Tag>
        </Space>
        {actions && <Space>{actions}</Space>}
      </Space>
    </Card>
  )
}
