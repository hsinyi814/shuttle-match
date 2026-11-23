import type { ApiErrorBody } from './types'

export class ApiError extends Error {
  status: number
  code: string
  details: Record<string, unknown>

  constructor(status: number, body: ApiErrorBody) {
    super(body.message)
    this.status = status
    this.code = body.code
    this.details = body.details ?? {}
  }
}

// 錯誤碼 → 使用者看得懂的提示（docs/02 第 3 章；其餘碼為補充）
const MESSAGES: Record<string, string> = {
  SLOT_TAKEN: '這個時段剛被預約了，請重新選擇',
  INVITATION_FULL: '人數已滿',
  LEVEL_NOT_ALLOWED: '你的分級不在這場邀約接受的範圍內',
  ALREADY_JOINED: '你已經報名了',
  INVITATION_LOCKED: '已結算，無法再退出或取消',
  CREDIT_TOO_LOW: '信譽分數過低，暫時不能預約或報名',
  AUTH_REQUIRED: '請先登入',
  INVALID_CREDENTIALS: '帳號或密碼錯誤',
  ACCOUNT_EXISTS: '帳號已被註冊',
  ACCOUNT_PENDING: '球場方帳號尚未通過審核',
  ACCOUNT_SUSPENDED: '帳號已被停權',
  FORBIDDEN: '你沒有權限執行這個操作',
  NOT_FOUND: '找不到資料',
  VALIDATION_ERROR: '輸入內容有誤，請檢查後再試',
  SLOT_NOT_OPEN: '這個時段未開放',
  COURT_NO_EXISTS: '這個球場已經有相同編號的場地',
  COURT_CLOSED: '這個場地已關閉，不能新增或開放時段',
  SLOT_EXISTS: '這個場地在這一天、這個開始時間已經有時段了',
  HAS_RESERVATION_HISTORY: '這個時段曾有預約紀錄，不能刪除，只能關閉',
  INVITATION_CLOSED: '這場邀約已不開放報名',
  INVITATION_EXISTS: '這筆預約已經發起過邀約',
  INVITATION_TOO_LATE: '已過結算時間，無法發起邀約',
  HOST_CANNOT_LEAVE: '發起人不能退出，只能取消邀約單',
  RESERVATION_NOT_ACTIVE: '這筆預約已不是有效狀態',
  RESERVATION_HAS_LOCKED_INVITATION: '邀約單已鎖定，無法取消預約',
  ATTENDANCE_NOT_ALLOWED_YET: '現在還不能確認出席',
  ALREADY_CONFIRMED: '出席已經確認過',
  LEVEL_EXISTS: '分級名稱或排序重複',
  LEVEL_IN_USE: '這個分級還有人使用，不能刪除',
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return MESSAGES[err.code] ?? err.message
  return '發生未知錯誤，請稍後再試'
}
