import { get } from './client'
import type { Page, Slot, VenueDetail, VenueListItem } from './types'

export const searchVenues = (params: { q?: string; lat?: number; lng?: number; page?: number } = {}) =>
  get<Page<VenueListItem>>('/venues', params)

export const getVenue = (id: number) => get<VenueDetail>(`/venues/${id}`)
export const getVenueSlots = (id: number, date?: string) => get<Slot[]>(`/venues/${id}/slots`, { date })
