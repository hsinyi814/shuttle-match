// API 資料型別。大部分由後端的 OpenAPI 自動產生（schema.d.ts，執行 npm run gen:api 更新），
// 這裡只負責取好記的名字，其他檔案一律從這裡 import，不要直接 import schema.d.ts。
// 欄位名稱以 docs/04-api.md 與後端為準（snake_case）；後端改了欄位，npm run typecheck 就會報錯。
import type { components } from './schema'

type S = components['schemas']

export type Role = S['UserOut']['role']
export type UserStatus = S['UserOut']['status']
export type SlotStatus = S['SlotOut']['status']
export type ReservationStatus = S['ReservationOut']['status']
export type PayStatus = S['ReservationOut']['pay_status']
export type InvitationStatus = S['InvitationSummary']['status']
export type MyStatus = S['InvitationDetail']['my_status']
export type AttendStatus = NonNullable<S['Participant']['attend_status']>
export type AttendanceResult = S['AttendanceMark']['result']

// 帳號與分級
export type User = S['UserOut']
export type LoginResponse = S['LoginOut']
export type Level = S['LevelOut']
export type LevelInput = S['LevelIn']

// 球場、場地、時段
export type VenueListItem = S['VenueListItem']
export type VenueDetail = S['VenueDetail']
export type VenueInput = S['VenueIn']
export type Court = S['CourtOut']
export type CourtInput = S['CourtIn']
export type Slot = S['SlotOut']
export type SlotInput = S['SlotIn']
export type SlotUpdate = S['SlotUpdate']

// 預約
export type Reservation = S['ReservationOut']
export type CancelReservationResult = S['CancelOut']
export type ReservationAttendanceResult = S['app__reservations__schemas__AttendanceOut']

// 邀約
export type InvitationSummary = S['InvitationSummary']
export type InvitationDetail = S['InvitationDetail']
export type Participant = S['Participant']
export type JoinResult = S['JoinOut']
export type CreateInvitationBody = S['InvitationCreate']
export type AttendanceMark = S['AttendanceMark']
export type InvitationAttendanceResult = S['app__invitations__schemas__AttendanceOut']

// 信譽
export type PenaltyRecord = S['PenaltyRecord']
export type CreditInfo = S['CreditOut']

// ── 以下後端的 OpenAPI 沒有（或不是泛型／不屬於 API），手寫 ──

/** 分頁包裝。後端的 OpenAPI 每種清單各有一個型別（Page_ReservationOut_ 等），這裡用泛型統一 */
export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

/** 錯誤回應格式（docs/04 第 3 章）。OpenAPI 只描述 422 的預設格式，所以手寫 */
export interface ApiErrorBody {
  code: string
  message: string
  details: Record<string, unknown>
}

/** PATCH /invitations/{id}/participants/{user_id}/pay-status 的回應：後端目前沒有宣告回應型別，依 docs/04 手寫 */
export interface ParticipantPayResult {
  invitation_id: number
  user_id: number
  pay_status: PayStatus
}

/** 從 S-04 導到 S-05 時，用 router state 帶過去的資料（沒有 GET /slots/{id}，重新整理 S-05 會遺失，需導回 S-04） */
export interface ReserveLocationState {
  venue: { id: number; name: string }
  slot: Slot
}
