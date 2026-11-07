import { Card, Space, Tag, Typography } from 'antd'
import type { InvitationSummary } from '../api/types'
import { INVITATION_STATUS_LABEL } from '../utils/format'
import { Money } from './Money'
import { SlotTime } from './SlotTime'

/** 邀約卡片，S-08 邀約列表、S-09 邀約詳情上方共用。顯示 人數 n/上限 與 每人應付。 */
export function InvitationCard({ invitation: v }: { invitation: InvitationSummary }) {
  return (
    <Card size="small" style={{ marginBottom: 12 }}>
      <Space direction="vertical" size={4} style={{ width: '100%' }}>
        <Space>
          <Typography.Text strong>{v.title}</Typography.Text>
          <Tag color={v.status === 'open' ? 'green' : 'default'}>{INVITATION_STATUS_LABEL[v.status]}</Tag>
        </Space>
        <Typography.Text type="secondary">
          {v.venue.name}・場地 {v.court_no}
        </Typography.Text>
        <SlotTime date={v.slot.date} start_time={v.slot.start_time} end_time={v.slot.end_time} />
        <Space>
          <Typography.Text>
            {v.current_count}/{v.max_players} 人
          </Typography.Text>
          <span>
            每人 <Money value={v.per_person_fee} strong />
          </span>
        </Space>
        <Typography.Text type="secondary">
          接受 {v.min_level.name} 到 {v.max_level.name}・發起人 {v.host.nickname}
        </Typography.Text>
      </Space>
    </Card>
  )
}
