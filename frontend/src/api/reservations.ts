import { del, get, patch, post } from './client'
import type {
  AttendanceResult,
  CancelReservationResult,
  Page,
  PayStatus,
  Reservation,
  ReservationAttendanceResult,
  ReservationStatus,
} from './types'

// 球友
export const createReservation = (slot_id: number) => post<Reservation>('/reservations', { slot_id })
export const getMyReservations = () => get<Page<Reservation>>('/me/reservations')
export const getReservation = (id: number) => get<Reservation>(`/reservations/${id}`)
export const cancelReservation = (id: number) => del<CancelReservationResult>(`/reservations/${id}`)

// 球場方（S-14）
export const getOwnerReservations = (params: { venue_id?: number; date?: string; status?: ReservationStatus } = {}) =>
  get<Page<Reservation>>('/venue-owner/reservations', params)
export const setReservationPayStatus = (id: number, pay_status: PayStatus) =>
  patch<Reservation>(`/reservations/${id}/pay-status`, { pay_status })
export const confirmReservationAttendance = (id: number, result: AttendanceResult) =>
  patch<ReservationAttendanceResult>(`/reservations/${id}/attendance`, { result })
