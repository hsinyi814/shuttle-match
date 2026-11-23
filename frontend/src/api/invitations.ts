import { del, get, patch, post } from './client'
import type {
  AttendanceMark,
  CreateInvitationBody,
  InvitationAttendanceResult,
  InvitationDetail,
  InvitationSummary,
  JoinResult,
  Page,
  ParticipantPayResult,
  PayStatus,
} from './types'

export const createInvitation = (body: CreateInvitationBody) =>
  post<InvitationSummary>('/invitations', body)

export const listInvitations = (
  params: { date?: string; level_id?: number; lat?: number; lng?: number; page?: number } = {},
) =>
  get<Page<InvitationSummary>>('/invitations', params)

export const getMyInvitations = () => get<Page<InvitationSummary>>('/me/invitations')
export const getInvitation = (id: number) => get<InvitationDetail>(`/invitations/${id}`)
export const joinInvitation = (id: number) => post<JoinResult>(`/invitations/${id}/join`)
export const leaveInvitation = (id: number) => del<void>(`/invitations/${id}/join`)
export const cancelInvitation = (id: number) => post<InvitationSummary>(`/invitations/${id}/cancel`)

// 發起人確認出席（S-10）
export const confirmInvitationAttendance = (id: number, marks: AttendanceMark[]) =>
  post<InvitationAttendanceResult>(`/invitations/${id}/attendance`, { marks })
export const setParticipantPayStatus = (id: number, userId: number, pay_status: PayStatus) =>
  patch<ParticipantPayResult>(`/invitations/${id}/participants/${userId}/pay-status`, { pay_status })
