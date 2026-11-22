import { del, get, post, put } from './client'
import type {
  Court,
  CourtInput,
  Page,
  Slot,
  SlotStatus,
  SlotInput,
  SlotUpdate,
  VenueDetail,
  VenueInput,
  VenueListItem,
} from './types'

// 球友
export const searchVenues = (params: { q?: string; lat?: number; lng?: number; page?: number } = {}) =>
  get<Page<VenueListItem>>('/venues', params)
export const getVenue = (id: number) => get<VenueDetail>(`/venues/${id}`)
// status 預設 open；'all' 只有該球場的球場方能帶（S-13），其他人回 FORBIDDEN
export const getVenueSlots = (id: number, date?: string, status?: SlotStatus | 'all') =>
  get<Slot[]>(`/venues/${id}/slots`, { date, status })

// 球場方（S-12、S-13）
export const getMyVenues = () => get<VenueDetail[]>('/me/venues')
export const createVenue = (body: VenueInput) => post<VenueDetail>('/venues', body)
export const updateVenue = (id: number, body: VenueInput) => put<VenueDetail>(`/venues/${id}`, body)
export const createCourt = (venueId: number, body: CourtInput) => post<Court>(`/venues/${venueId}/courts`, body)
export const updateCourt = (id: number, body: CourtInput) => put<Court>(`/courts/${id}`, body)
export const createSlot = (courtId: number, body: SlotInput) => post<Slot>(`/courts/${courtId}/slots`, body)
export const updateSlot = (id: number, body: SlotUpdate) => put<Slot>(`/slots/${id}`, body)
export const deleteSlot = (id: number) => del<void>(`/slots/${id}`)
