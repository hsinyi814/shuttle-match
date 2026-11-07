import { createBrowserRouter } from 'react-router-dom'
import { RequireAuth } from './auth/RequireAuth'
import { AppLayout } from './layouts/AppLayout'
import { AuthLayout } from './layouts/AuthLayout'
import { S01Login } from './pages/S01Login'
import { S02Profile } from './pages/S02Profile'
import { S03Home } from './pages/S03Home'
import { S04VenueDetail } from './pages/S04VenueDetail'
import { S05ReserveConfirm } from './pages/S05ReserveConfirm'
import { S06MyReservations } from './pages/S06MyReservations'
import { S07InvitationNew } from './pages/S07InvitationNew'
import { S08InvitationList } from './pages/S08InvitationList'
import { S09InvitationDetail } from './pages/S09InvitationDetail'
import { S10Attendance } from './pages/S10Attendance'
import { S11Credit } from './pages/S11Credit'
import { S12VenueManage } from './pages/S12VenueManage'
import { S13SlotManage } from './pages/S13SlotManage'
import { S14OwnerReservations } from './pages/S14OwnerReservations'
import { S15OwnerApproval } from './pages/S15OwnerApproval'
import { S16UserManage } from './pages/S16UserManage'
import { S17LevelManage } from './pages/S17LevelManage'

// 畫面編號對應 docs/02 第 3 章
export const router = createBrowserRouter([
  { element: <AuthLayout />, children: [{ path: '/login', element: <S01Login /> }] },
  {
    element: <AppLayout />,
    children: [
      {
        element: <RequireAuth roles={['player']} />,
        children: [
          { path: '/', element: <S03Home /> },
          { path: '/profile', element: <S02Profile /> },
          { path: '/venues/:venueId', element: <S04VenueDetail /> },
          { path: '/reserve/:slotId', element: <S05ReserveConfirm /> },
          { path: '/me/reservations', element: <S06MyReservations /> },
          { path: '/invitations/new', element: <S07InvitationNew /> },
          { path: '/invitations', element: <S08InvitationList /> },
          { path: '/invitations/:invitationId', element: <S09InvitationDetail /> },
          { path: '/invitations/:invitationId/attendance', element: <S10Attendance /> },
          { path: '/me/credit', element: <S11Credit /> },
        ],
      },
      {
        element: <RequireAuth roles={['venue_owner']} />,
        children: [
          { path: '/owner/venues', element: <S12VenueManage /> },
          { path: '/owner/slots', element: <S13SlotManage /> },
          { path: '/owner/reservations', element: <S14OwnerReservations /> },
        ],
      },
      {
        element: <RequireAuth roles={['admin']} />,
        children: [
          { path: '/admin/owners', element: <S15OwnerApproval /> },
          { path: '/admin/users', element: <S16UserManage /> },
          { path: '/admin/levels', element: <S17LevelManage /> },
        ],
      },
    ],
  },
])
