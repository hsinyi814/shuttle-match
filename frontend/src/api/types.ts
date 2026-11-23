// 欄位名稱必須與 docs/04-api.md 一致（snake_case），不要自己改名。

export type Role = 'player' | 'venue_owner' | 'admin'
export type UserStatus = 'active' | 'pending' | 'suspended'
export type SlotStatus = 'open' | 'booked' | 'closed'
export type ReservationStatus = 'active' | 'cancelled' | 'completed' | 'no_show'
export type PayStatus = 'unpaid' | 'paid'
export type InvitationStatus = 'open' | 'locked' | 'completed' | 'cancelled'
export type MyStatus = 'not_joined' | 'joined' | 'host'

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export interface ApiErrorBody {
  code: string
  message: string
  details: Record<string, unknown>
}

export interface User {
  id: number
  account: string
  nickname: string
  role: Role
  status: UserStatus
  level_id: number | null
  credit_score: number
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  user: { id: number; nickname: string; role: Role }
}

export interface Level {
  id: number
  name: string
  description: string | null
  sort_order: number
}

export interface VenueListItem {
  id: number
  name: string
  address: string
  latitude: number
  longitude: number
  distance_km?: number // 只在帶 lat、lng 時出現
  min_price: number | null
}

export interface Court {
  id: number
  court_no: string
  floor_type: string | null
  status: 'active' | 'closed'
}

export interface VenueDetail extends Omit<VenueListItem, 'distance_km' | 'min_price'> {
  open_hours: string | null
  phone: string | null
  courts: Court[]
}

export interface Slot {
  id: number
  court_id: number
  court_no: string
  date: string
  start_time: string
  end_time: string
  price: number
  status: SlotStatus
}

export interface Reservation {
  id: number
  status: ReservationStatus
  pay_status: PayStatus
  total_fee: number
  invitation_id: number | null
  slot: {
    id: number
    date: string
    start_time: string
    end_time: string
    court_no: string
    venue: { id: number; name: string }
  }
}

export interface CancelReservationResult {
  id: number
  status: 'cancelled'
  late_cancel: boolean
  penalty_points: number
}

export interface InvitationSummary {
  id: number
  title: string
  status: InvitationStatus
  venue: { id: number; name: string }
  court_no: string
  slot: { date: string; start_time: string; end_time: string }
  max_players: number
  current_count: number
  min_level: { id: number; name: string }
  max_level: { id: number; name: string }
  settle_at: string
  total_fee: number
  per_person_fee: number
  host: { nickname: string }
}

export type AttendStatus = 'registered' | 'attended' | 'no_show'

export interface Participant {
  nickname: string
  level: string | null
  is_host: boolean
  // 只有查看者是發起人（my_status 為 host）時才有，供 S-10 使用（docs/04 5.5）
  user_id?: number
  attend_status?: AttendStatus
  pay_status?: PayStatus
}

export interface InvitationDetail extends InvitationSummary {
  participants: Participant[]
  my_status: MyStatus
}

export interface JoinResult {
  id: number
  current_count: number
  per_person_fee: number
  my_status: 'joined'
}

export interface CreateInvitationBody {
  reservation_id: number
  title: string
  max_players: number
  min_level_id: number
  max_level_id: number
}

export interface PenaltyRecord {
  id: number
  type: 'participant_no_show' | 'host_no_show' | 'late_cancel' | 'admin_adjust'
  points: number // 分數變動值：扣分為負數，管理員調整可正可負
  reason: string | null // 只有 admin_adjust 會有值
  invitation_id: number | null
  reservation_id: number | null
  created_at: string
}

export interface CreditInfo {
  credit_score: number
  penalties: PenaltyRecord[]
}

export interface VenueInput {
  name: string
  address: string
  latitude: number
  longitude: number
  open_hours?: string | null
  phone?: string | null
}

export interface CourtInput {
  court_no: string
  floor_type?: string | null
  status?: 'active' | 'closed'
}

export interface SlotInput {
  date: string
  start_time: string
  end_time: string
  price: number
}

export interface SlotUpdate {
  price?: number
  status?: 'open' | 'closed'
}

export type AttendanceResult = 'attended' | 'no_show'

export interface ReservationAttendanceResult {
  id: number
  status: 'completed' | 'no_show'
  penalty: { type: string; points: number } | null
}

export interface AttendanceMark {
  user_id: number
  result: AttendanceResult
}

export interface InvitationAttendanceResult {
  status: 'completed'
  penalties: { user_id: number; type: string; points: number }[]
}

export interface ParticipantPayResult {
  invitation_id: number
  user_id: number
  pay_status: PayStatus
}

export interface LevelInput {
  name: string
  description?: string | null
  sort_order: number
}

/** 從 S-04 導到 S-05 時，用 router state 帶過去的資料（沒有 GET /slots/{id}，重新整理 S-05 會遺失，需導回 S-04） */
export interface ReserveLocationState {
  venue: { id: number; name: string }
  slot: Slot
}
