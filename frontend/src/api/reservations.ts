import { del, get, post } from './client'
import type { CancelReservationResult, Page, Reservation } from './types'

export const createReservation = (slot_id: number) => post<Reservation>('/reservations', { slot_id })
export const getMyReservations = () => get<Page<Reservation>>('/me/reservations')
export const cancelReservation = (id: number) => del<CancelReservationResult>(`/reservations/${id}`)
