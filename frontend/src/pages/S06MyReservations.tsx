import { Button, Tabs, message } from 'antd'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/errors'
import { getMyInvitations } from '../api/invitations'
import { cancelReservation, getMyReservations } from '../api/reservations'
import type { InvitationSummary, Reservation } from '../api/types'
import { ConfirmButton } from '../components/ConfirmButton'
import { InvitationCard } from '../components/InvitationCard'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'
import { ReservationCard } from '../components/ReservationCard'

// S-06 我的預約：預約清單（取消、發起邀約入口）與我的邀約（我發起的與我參加的）。
export function S06MyReservations() {
  const navigate = useNavigate()

  const [reservations, setReservations] = useState<Reservation[]>([])
  const [invitations, setInvitations] = useState<InvitationSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [cancellingId, setCancellingId] = useState<number | null>(null)

  const load = useCallback(async () => {
    const [r, i] = await Promise.all([getMyReservations(), getMyInvitations()])
    setReservations(r.items)
    setInvitations(i.items)
  }, [])

  useEffect(() => {
    let cancelled = false
    load()
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [load])

  const cancel = async (r: Reservation) => {
    setCancellingId(r.id)
    try {
      const result = await cancelReservation(r.id)
      if (result.late_cancel) {
        message.warning(`已取消。因為太接近開打時間，信譽扣 ${result.penalty_points} 分`)
      } else {
        message.success('已取消預約')
      }
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setCancellingId(null)
    }
  }

  const actionsOf = (r: Reservation) => {
    if (r.status !== 'active') return null
    return (
      <>
        {r.invitation_id == null ? (
          <Button type="primary" onClick={() => navigate(`/invitations/new?reservation_id=${r.id}`)}>
            發起邀約
          </Button>
        ) : (
          <Link to={`/invitations/${r.invitation_id}`}>查看邀約</Link>
        )}
        <ConfirmButton
          confirmTitle="確定要取消這筆預約嗎？"
          loading={cancellingId === r.id}
          onConfirm={() => cancel(r)}
        >
          取消預約
        </ConfirmButton>
      </>
    )
  }

  return (
    <>
      <PageTitle code="S-06" title="我的預約" extra={<Link to="/">找球場</Link>} />
      <PageState loading={loading} error={error}>
        <Tabs
          items={[
            {
              key: 'reservations',
              label: `我的預約（${reservations.length}）`,
              children:
                reservations.length === 0 ? (
                  <PageState
                    loading={false}
                    error={null}
                    empty
                    emptyText="還沒有預約，去找個球場吧"
                    emptyAction={
                      <Link to="/">
                        <Button type="primary">找球場</Button>
                      </Link>
                    }
                  >
                    {null}
                  </PageState>
                ) : (
                  reservations.map((r) => <ReservationCard key={r.id} reservation={r} actions={actionsOf(r)} />)
                ),
            },
            {
              key: 'invitations',
              label: `我的邀約（${invitations.length}）`,
              children:
                invitations.length === 0 ? (
                  <PageState
                    loading={false}
                    error={null}
                    empty
                    emptyText="還沒有發起或參加過邀約"
                    emptyAction={
                      <Link to="/invitations">
                        <Button>看看大家的邀約</Button>
                      </Link>
                    }
                  >
                    {null}
                  </PageState>
                ) : (
                  invitations.map((v) => (
                    <Link key={v.id} to={`/invitations/${v.id}`} style={{ display: 'block', color: 'inherit' }}>
                      <InvitationCard invitation={v} />
                    </Link>
                  ))
                ),
            },
          ]}
        />
      </PageState>
    </>
  )
}
