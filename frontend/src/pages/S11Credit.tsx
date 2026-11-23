import { Alert, Card, Empty, List, Space, Statistic, Typography } from 'antd'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCredit } from '../api/auth'
import type { CreditInfo, PenaltyRecord } from '../api/types'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { formatDateTime } from '../utils/format'

// 低於這個分數不能預約與報名（docs/03 CREDIT_MIN_TO_BOOK）
const CREDIT_MIN_TO_BOOK = 60

const PENALTY_TYPE_LABEL: Record<PenaltyRecord['type'], string> = {
  participant_no_show: '邀約未出席',
  host_no_show: '預約未到場',
  late_cancel: '逾時取消預約',
  admin_adjust: '管理員調整',
}

// S-11 信譽紀錄：目前分數與扣分紀錄（GET /me/credit）。points 扣分為負數、管理員調整可正可負（docs/04 5.8）。
export function S11Credit() {
  const [credit, setCredit] = useState<CreditInfo>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    let cancelled = false
    getCredit()
      .then((res) => !cancelled && setCredit(res))
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  // docs/04 沒規定順序，新的在上
  const records = [...(credit?.penalties ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at) || b.id - a.id)
  const tooLow = credit !== undefined && credit.credit_score < CREDIT_MIN_TO_BOOK

  return (
    <>
      <PageTitle code="S-11" title="信譽紀錄" />
      <PageState loading={loading} error={error}>
        {credit && (
          <>
            <Card size="small" style={{ marginBottom: 12 }}>
              <Statistic
                title="目前信譽分數"
                value={credit.credit_score}
                valueStyle={tooLow ? { color: '#cf1322' } : undefined}
              />
              <Typography.Text type="secondary">
                低於 {CREDIT_MIN_TO_BOOK} 分不能預約場地與報名邀約
              </Typography.Text>
            </Card>
            {tooLow && (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="信譽分數過低，暫時不能預約或報名"
              />
            )}
            <Card size="small" title="扣分紀錄">
              {records.length === 0 ? (
                <Empty description="目前沒有扣分紀錄" />
              ) : (
                <List
                  dataSource={records}
                  renderItem={(r) => (
                    <List.Item
                      extra={
                        <Typography.Text strong type={r.points < 0 ? 'danger' : 'success'}>
                          {r.points > 0 ? `+${r.points}` : r.points} 分
                        </Typography.Text>
                      }
                    >
                      <Space direction="vertical" size={0}>
                        <Typography.Text>{PENALTY_TYPE_LABEL[r.type] ?? r.type}</Typography.Text>
                        {r.reason && <Typography.Text type="secondary">原因：{r.reason}</Typography.Text>}
                        {r.invitation_id !== null && (
                          <Link to={`/invitations/${r.invitation_id}`}>查看邀約</Link>
                        )}
                        <Typography.Text type="secondary">{formatDateTime(r.created_at)}</Typography.Text>
                      </Space>
                    </List.Item>
                  )}
                />
              )}
            </Card>
          </>
        )}
      </PageState>
    </>
  )
}
