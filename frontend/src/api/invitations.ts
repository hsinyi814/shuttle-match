import { del, get, post } from './client'
import type {
  CreateInvitationBody,
  InvitationDetail,
  InvitationSummary,
  JoinResult,
  Page,
} from './types'

export const createInvitation = (body: CreateInvitationBody) =>
  post<InvitationSummary>('/invitations', body)

export const listInvitations = (params: { date?: string; level_id?: number; lat?: number; lng?: number } = {}) =>
  get<Page<InvitationSummary>>('/invitations', params)

export const getInvitation = (id: number) => get<InvitationDetail>(`/invitations/${id}`)
export const joinInvitation = (id: number) => post<JoinResult>(`/invitations/${id}/join`)
export const leaveInvitation = (id: number) => del<void>(`/invitations/${id}/join`)
export const cancelInvitation = (id: number) => post<InvitationSummary>(`/invitations/${id}/cancel`)
