import { Card, Progress, Space, Tag, Typography, theme } from 'antd'
import type { InvitationSummary } from '../api/types'
import { INVITATION_DISPLAY_LABEL, invitationDisplayStatus } from '../utils/format'
import { Money } from './Money'
import { SlotTime } from './SlotTime'

/** 邀約卡片，S-08 邀約列表、S-09 邀約詳情上方共用。顯示 人數 n/上限（含進度條）與 每人應付。 */
export function InvitationCard({ invitation: v }: { invitation: InvitationSummary }) {
  const { token } = theme.useToken()

  // 標題旁的標籤：開放報名（綠）、已額滿（橘）、其餘（已結算、已完成、已取消）灰色
  const display = invitationDisplayStatus(v)
  const tagColor = display === 'open' ? 'green' : display === 'full' ? 'orange' : 'default'

  const open = display === 'open' // 還有名額、可以報名
  const remaining = v.max_players - v.current_count
  const almostFull = open && remaining <= 2
  // 還有名額：綠色；只剩 1 到 2 位：橘色提醒；額滿或不是開放中：灰色
  const barColor = !open ? token.colorTextQuaternary : almostFull ? token.colorPrimary : token.colorSuccess
  const hint = almostFull ? `只剩 ${remaining} 位` : `還缺 ${remaining} 人`

  return (
    <Card size="small" style={{ marginBottom: 12 }}>
      <Space direction="vertical" size={4} style={{ width: '100%' }}>
        <Space>
          <Typography.Text strong>{v.title}</Typography.Text>
          <Tag color={tagColor}>{INVITATION_DISPLAY_LABEL[display]}</Tag>
        </Space>
        <Typography.Text type="secondary">
          {v.venue.name}・場地 {v.court_no}
        </Typography.Text>
        <SlotTime date={v.slot.date} start_time={v.slot.start_time} end_time={v.slot.end_time} />
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
            <Space size={8}>
              <Typography.Text>
                {v.current_count}/{v.max_players} 人
              </Typography.Text>
              {open && (
                <Typography.Text
                  style={{ fontSize: 12, color: almostFull ? token.colorPrimary : undefined }}
                  type={almostFull ? undefined : 'secondary'}
                >
                  {hint}
                </Typography.Text>
              )}
            </Space>
            <span>
              每人 <Money value={v.per_person_fee} strong />
            </span>
          </div>
          <Progress
            percent={Math.min(100, Math.round((v.current_count / v.max_players) * 100))}
            showInfo={false}
            size="small"
            strokeColor={barColor}
            trailColor={token.colorBorderSecondary}
            style={{ marginBottom: 0 }}
          />
        </div>
        <Typography.Text type="secondary">
          接受 {v.min_level.name} 到 {v.max_level.name}・發起人 {v.host.nickname}
        </Typography.Text>
      </Space>
    </Card>
  )
}
