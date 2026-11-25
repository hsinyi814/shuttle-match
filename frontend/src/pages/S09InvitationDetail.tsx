import { Alert, Button, Card, Descriptions, List, Space, Tag, Typography, message } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, errorMessage } from '../api/errors'
import { cancelInvitation, getInvitation, joinInvitation, leaveInvitation } from '../api/invitations'
import type { InvitationDetail } from '../api/types'
import { ConfirmButton } from '../components/ConfirmButton'
import { InvitationCard } from '../components/InvitationCard'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { formatDateTime } from '../utils/format'

// S-09 邀約詳情：參加者（只顯示暱稱與分級，NFR-06）與報名、退出、取消。
export function S09InvitationDetail() {
  const { invitationId } = useParams()
  const id = Number(invitationId)
  const validId = Number.isInteger(id) && id > 0

  const [invitation, setInvitation] = useState<InvitationDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [acting, setActing] = useState(false)
  // 換到另一筆邀約後，上一筆晚到的重新載入結果要丟掉
  const currentId = useRef(id)

  useEffect(() => {
    currentId.current = id
    setActing(false)
    setInvitation(null)
    setError(null)
    if (!validId) {
      setError(new ApiError(404, { code: 'NOT_FOUND', message: '找不到這場邀約', details: {} }))
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    getInvitation(id)
      .then((data) => !cancelled && setInvitation(data))
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [id, validId])

  // 操作完不論成功或失敗都重新載入，畫面才會是最新的人數、金額與狀態。
  // 重新載入失敗時改顯示整頁錯誤，不讓舊資料與還能按的按鈕留在畫面上。
  const run = async (action: () => Promise<unknown>, successText: string) => {
    const targetId = id
    setActing(true)
    try {
      await action()
      message.success(successText)
    } catch (e) {
      message.error(errorMessage(e))
    }
    try {
      const data = await getInvitation(targetId)
      if (currentId.current === targetId) setInvitation(data)
    } catch (e) {
      if (currentId.current === targetId) setError(e)
    } finally {
      if (currentId.current === targetId) setActing(false)
    }
  }

  // 已過結算時間但排程還沒執行時，視同已鎖定（UC-07）
  const isPastSettle = (v: InvitationDetail) => new Date(v.settle_at).getTime() <= Date.now()

  const join = () =>
    run(async () => {
      const result = await joinInvitation(id)
      // 先套用報名回應的人數與金額，重新載入失敗時畫面也不會停在舊數字
      setInvitation((prev) =>
        prev && prev.id === result.id
          ? { ...prev, current_count: result.current_count, per_person_fee: result.per_person_fee, my_status: result.my_status }
          : prev,
      )
    }, '已報名')

  const renderActions = (v: InvitationDetail) => {
    if (v.status !== 'open' || isPastSettle(v)) {
      const text =
        v.status === 'cancelled'
          ? '這場邀約已取消'
          : v.status === 'completed'
            ? '這場邀約已結束'
            : v.status === 'locked'
              ? '已結算，人數與每人金額已鎖定，無法再報名、退出或取消'
              : '已過結算時間，無法再報名、退出或取消'
      // 發起人在鎖定後到 S-10 確認出席與付款（UC-08）
      const toAttendance = v.my_status === 'host' && (v.status === 'locked' || v.status === 'completed')
      return (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Alert type="info" showIcon message={text} />
          {toAttendance && (
            <Link to={`/invitations/${v.id}/attendance`}>
              <Button type={v.status === 'locked' ? 'primary' : 'default'} block>
                {v.status === 'locked' ? '確認出席與付款' : '查看出席與付款'}
              </Button>
            </Link>
          )}
        </Space>
      )
    }

    if (v.my_status === 'host') {
      return (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Typography.Text type="secondary">你是這場邀約的發起人；取消後預約仍保留在你名下</Typography.Text>
          <ConfirmButton confirmTitle="確定要取消這場邀約嗎？已報名的人都會一起取消，預約仍保留在你名下" loading={acting} onConfirm={() => run(() => cancelInvitation(id), '已取消邀約')}>
            取消邀約
          </ConfirmButton>
        </Space>
      )
    }

    if (v.my_status === 'joined') {
      return (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Typography.Text type="secondary">你已報名這場邀約</Typography.Text>
          <ConfirmButton confirmTitle="確定要退出這場邀約嗎？" loading={acting} onConfirm={() => run(() => leaveInvitation(id), '已退出')}>
            退出
          </ConfirmButton>
        </Space>
      )
    }

    const full = v.current_count >= v.max_players
    return (
      <Button type="primary" block disabled={full} loading={acting} onClick={join}>
        {full ? '人數已滿' : '報名'}
      </Button>
    )
  }

  return (
    <>
      <PageTitle code="S-09" title="邀約詳情" extra={<Link to="/invitations">回邀約列表</Link>} />
      <PageState loading={loading} error={error}>
        {invitation && (
          <>
            {/* 已過結算時間時，卡片的狀態標籤也顯示「已結算」，與下方說明一致 */}
            <InvitationCard
              invitation={invitation.status === 'open' && isPastSettle(invitation) ? { ...invitation, status: 'locked' } : invitation}
            />
            <Card size="small" style={{ marginBottom: 12 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="結算時間">{formatDateTime(invitation.settle_at)}</Descriptions.Item>
                <Descriptions.Item label="場地總費用">
                  <Money value={invitation.total_fee} />
                </Descriptions.Item>
              </Descriptions>
              <Typography.Text type="secondary">每人應付依目前人數均分，無條件進位到整數元；結算時鎖定人數與金額</Typography.Text>
            </Card>
            <Card size="small" title="參加者" style={{ marginBottom: 12 }}>
              <List
                size="small"
                dataSource={invitation.participants}
                locale={{ emptyText: '目前沒有參加者' }}
                renderItem={(p) => (
                  <List.Item>
                    <Space wrap>
                      <Typography.Text>{p.nickname}</Typography.Text>
                      {p.is_host && <Tag color="orange">發起人</Tag>}
                    </Space>
                    <Typography.Text type="secondary">{p.level ?? '未自評分級'}</Typography.Text>
                  </List.Item>
                )}
              />
            </Card>
            {renderActions(invitation)}
          </>
        )}
      </PageState>
    </>
  )
}
