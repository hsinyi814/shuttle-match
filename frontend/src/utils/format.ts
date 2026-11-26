// 顯示格式統一放這裡；畫面不要自己格式化金額、日期、時段。
import type { InvitationStatus, PayStatus, ReservationStatus } from '../api/types'

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六']

/** 1200 → "1,200 元"（金額是整數元，見 docs/04） */
export function formatMoney(value: number): string {
  return `${value.toLocaleString('zh-TW')} 元`
}

/** "2026-11-20" → "11/20（五）" */
export function formatDay(date: string): string {
  const [, m, d] = date.split('-').map(Number)
  // 日期字串本身沒有時區，用 UTC 取星期才不會因本機時區差一天
  const weekday = WEEKDAYS[new Date(`${date}T00:00:00Z`).getUTCDay()]
  return `${m}/${d}（${weekday}）`
}

/** ("2026-11-20", "19:00", "21:00") → "11/20（五）19:00–21:00" */
export function formatSlot(date: string, startTime: string, endTime: string): string {
  return `${formatDay(date)}${startTime}–${endTime}`
}

/** 今天的日期（YYYY-MM-DD），以 Asia/Taipei 為準，不受使用者本機時區影響（BR-15） */
export function taipeiToday(): string {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(new Date())
}

/** ("2026-11-30", 2) → "2026-12-02" */
export function addDays(date: string, days: number): string {
  const [y, m, d] = date.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10)
}

/** ISO 8601 時間戳 → "11/20 17:00"，一律以 Asia/Taipei 顯示（BR-15） */
export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat('zh-TW', {
    timeZone: 'Asia/Taipei',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    // 用 hourCycle h23（0 到 23 點）；hour12: false 在部分環境會把午夜顯示成 24:00
    hourCycle: 'h23',
  }).format(new Date(iso))
}

export const RESERVATION_STATUS_LABEL: Record<ReservationStatus, string> = {
  active: '有效',
  cancelled: '已取消',
  completed: '已完成',
  no_show: '未到',
}

export const PAY_STATUS_LABEL: Record<PayStatus, string> = {
  unpaid: '未付款',
  paid: '已付款',
}

export const INVITATION_STATUS_LABEL: Record<InvitationStatus, string> = {
  open: '開放報名',
  locked: '已結算',
  completed: '已完成',
  cancelled: '已取消',
}

/** 畫面上邀約標籤的狀態：資料庫的四種狀態，加上畫面算出來的「已額滿」（額滿不是資料庫狀態，狀態仍是 open） */
export type InvitationDisplayStatus = InvitationStatus | 'full'

export const INVITATION_DISPLAY_LABEL: Record<InvitationDisplayStatus, string> = {
  ...INVITATION_STATUS_LABEL,
  full: '已額滿',
}

/**
 * 邀約標籤要顯示哪一種：
 * - open 但已過結算時間（排程還沒跑）：視同已結算，跟後端一致（不能報名、退出、取消）
 * - open 且人數已滿：已額滿
 * - 其他：照資料庫的狀態
 */
export function invitationDisplayStatus(
  v: { status: InvitationStatus; max_players: number; current_count: number; settle_at: string },
  now: number = Date.now(),
): InvitationDisplayStatus {
  if (v.status === 'open') {
    if (new Date(v.settle_at).getTime() <= now) return 'locked'
    if (v.current_count >= v.max_players) return 'full'
  }
  return v.status
}
