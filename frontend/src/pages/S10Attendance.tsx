import { Alert, Button, Card, List, Radio, Space, Tag, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ApiError, errorMessage } from '../api/errors'
import { confirmInvitationAttendance, getInvitation, setParticipantPayStatus } from '../api/invitations'
import type { AttendanceResult, InvitationDetail, Participant, PayStatus } from '../api/types'
import { ConfirmButton } from '../components/ConfirmButton'
import { InvitationCard } from '../components/InvitationCard'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { PAY_STATUS_LABEL } from '../utils/format'

// 未出席每人扣的分數（docs/03 PENALTY_PARTICIPANT），只用在確認視窗的說明
const PENALTY_PARTICIPANT = 10

const ATTEND_LABEL: Record<'attended' | 'no_show', { text: string; color: string }> = {
  attended: { text: '出席', color: 'green' },
  no_show: { text: '未出席', color: 'red' },
}

const startAtOf = (v: InvitationDetail) => new Date(`${v.slot.date}T${v.slot.start_time.slice(0, 5)}:00+08:00`).getTime()

// S-10 出席確認：發起人在邀約鎖定且開打後，標記每位參加者出席或未出席並送出（UC-08），並更新參加者付款狀態。
// 參加者的 user_id、attend_status、pay_status 只有發起人拿得到（docs/04 5.5）。
export function S10Attendance() {
  const { invitationId } = useParams()
  const id = Number(invitationId)
  const validId = Number.isInteger(id) && id > 0
  const navigate = useNavigate()

  const [invitation, setInvitation] = useState<InvitationDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [marks, setMarks] = useState<Record<number, AttendanceResult>>({})
  const [submitting, setSubmitting] = useState(false)
  const [payingId, setPayingId] = useState<number | null>(null)
  const [, setTick] = useState(0)
  const loadSeq = useRef(0)

  // replace：第一次載入，失敗顯示整頁錯誤；refresh：送出後重新載入，失敗只提示
  const load = useCallback(
    async (mode: 'replace' | 'refresh') => {
      const seq = ++loadSeq.current
      if (mode === 'replace') {
        setLoading(true)
        setError(null)
        setInvitation(null)
      }
      try {
        const data = await getInvitation(id)
        if (seq === loadSeq.current) setInvitation(data)
      } catch (e) {
        if (seq !== loadSeq.current) return
        if (mode === 'replace') setError(e)
        else message.error(errorMessage(e))
      } finally {
        if (seq === loadSeq.current) setLoading(false)
      }
    },
    [id],
  )

  useEffect(() => {
    setMarks({})
    if (!validId) {
      loadSeq.current++
      setInvitation(null)
      setError(new ApiError(404, { code: 'NOT_FOUND', message: '找不到這場邀約', details: {} }))
      setLoading(false)
      return
    }
    load('replace')
  }, [validId, load])

  // 開打時間一到就要能確認，每分鐘重新繪製一次
  useEffect(() => {
    const timer = setInterval(() => setTick((t) => t + 1), 60000)
    return () => clearInterval(timer)
  }, [])

  const back = (
    <Button size="small" onClick={() => navigate(`/invitations/${validId ? id : ''}`)}>
      回邀約詳情
    </Button>
  )

  const guests = invitation?.participants.filter((p) => !p.is_host) ?? []
  const allMarked = guests.every((p) => typeof p.user_id === 'number' && marks[p.user_id] !== undefined)
  const noShowCount = guests.filter((p) => typeof p.user_id === 'number' && marks[p.user_id] === 'no_show').length

  const submit = async () => {
    if (!invitation || !allMarked) return
    setSubmitting(true)
    try {
      const res = await confirmInvitationAttendance(
        invitation.id,
        guests.map((p) => ({ user_id: p.user_id as number, result: marks[p.user_id as number] })),
      )
      message.success(res.penalties.length > 0 ? `已確認出席，${res.penalties.length} 位未出席者已扣分` : '已確認出席')
    } catch (e) {
      message.error(errorMessage(e))
    }
    await load('refresh')
    setSubmitting(false)
  }

  const togglePay = async (p: Participant) => {
    if (!invitation || typeof p.user_id !== 'number') return
    const next: PayStatus = p.pay_status === 'paid' ? 'unpaid' : 'paid'
    setPayingId(p.user_id)
    try {
      const res = await setParticipantPayStatus(invitation.id, p.user_id, next)
      message.success('已更新付款狀態')
      setInvitation((prev) =>
        prev && prev.id === res.invitation_id
          ? { ...prev, participants: prev.participants.map((x) => (x.user_id === res.user_id ? { ...x, pay_status: res.pay_status } : x)) }
          : prev,
      )
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setPayingId(null)
    }
  }

  const renderBody = (v: InvitationDetail) => {
    if (v.my_status !== 'host') return <Alert type="warning" showIcon message="只有發起人可以確認出席" action={back} />
    if (v.status === 'cancelled') return <Alert type="info" showIcon message="這場邀約已取消" action={back} />
    if (v.status === 'open') return <Alert type="info" showIcon message="邀約結算鎖定、開打後才能確認出席" action={back} />
    // 發起人應該拿得到每位參加者的 user_id；拿不到表示後端還沒照 docs/04 5.5 提供
    if (guests.some((p) => typeof p.user_id !== 'number')) {
      return <Alert type="error" showIcon message="無法取得參加者資料，請稍後再試" action={back} />
    }

    const completed = v.status === 'completed'
    const started = startAtOf(v) <= Date.now()

    return (
      <>
        {completed ? (
          <Alert type="success" showIcon message="出席已確認，這場邀約已完成" style={{ marginBottom: 12 }} />
        ) : !started ? (
          <Alert type="info" showIcon message="開打後才能確認出席；付款狀態現在就可以更新" style={{ marginBottom: 12 }} />
        ) : guests.length === 0 ? (
          <Typography.Paragraph type="secondary">除了你沒有其他參加者，送出後這場邀約就完成了</Typography.Paragraph>
        ) : (
          <Typography.Paragraph type="secondary">
            請逐一標記每位參加者，全部標完才能送出；未出席者每人扣 {PENALTY_PARTICIPANT} 分，送出後不能修改
          </Typography.Paragraph>
        )}

        <Card size="small" title="參加者" style={{ marginBottom: 12 }}>
          <List
            dataSource={guests}
            locale={{ emptyText: '除了你沒有其他參加者' }}
            renderItem={(p) => {
              const uid = p.user_id as number
              const result = completed ? p.attend_status : marks[uid]
              return (
                <List.Item>
                  <Space direction="vertical" size={6} style={{ width: '100%' }}>
                    <Space wrap>
                      <Typography.Text strong>{p.nickname}</Typography.Text>
                      <Typography.Text type="secondary">{p.level ?? '未自評分級'}</Typography.Text>
                      {completed && (result === 'attended' || result === 'no_show') && (
                        <Tag color={ATTEND_LABEL[result].color}>{ATTEND_LABEL[result].text}</Tag>
                      )}
                    </Space>
                    {!completed && started && (
                      <Radio.Group
                        optionType="button"
                        buttonStyle="solid"
                        value={marks[uid]}
                        disabled={submitting}
                        onChange={(e) => setMarks((prev) => ({ ...prev, [uid]: e.target.value as AttendanceResult }))}
                        options={[
                          { value: 'attended', label: '出席' },
                          { value: 'no_show', label: '未出席' },
                        ]}
                        aria-label={`${p.nickname} 的出席`}
                      />
                    )}
                    <Space wrap>
                      <Tag color={p.pay_status === 'paid' ? 'green' : 'default'}>
                        {p.pay_status ? PAY_STATUS_LABEL[p.pay_status] : '付款狀態不明'}
                      </Tag>
                      <Button size="small" loading={payingId === uid} disabled={payingId !== null} onClick={() => togglePay(p)}>
                        {p.pay_status === 'paid' ? '改回未付款' : '標記已付款'}
                      </Button>
                    </Space>
                  </Space>
                </List.Item>
              )
            }}
          />
        </Card>

        {!completed && started && (
          allMarked ? (
            <ConfirmButton
              danger={noShowCount > 0}
              loading={submitting}
              confirmTitle={
                noShowCount > 0
                  ? `確定送出嗎？${noShowCount} 位未出席，每人扣 ${PENALTY_PARTICIPANT} 分，送出後不能修改`
                  : '確定送出嗎？送出後不能修改'
              }
              onConfirm={() => (submitting ? undefined : submit())}
            >
              送出出席確認
            </ConfirmButton>
          ) : (
            <Button disabled>還有 {guests.filter((p) => marks[p.user_id as number] === undefined).length} 位沒有標記</Button>
          )
        )}
      </>
    )
  }

  return (
    <>
      <PageTitle code="S-10" title="出席確認" />
      <PageState loading={loading} error={error}>
        {invitation && (
          <>
            <InvitationCard invitation={invitation} />
            {renderBody(invitation)}
          </>
        )}
      </PageState>
    </>
  )
}
