// 顯示格式統一放這裡；畫面不要自己格式化金額、日期、時段。
import type { InvitationStatus, PayStatus, ReservationStatus } from '../api/types'

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六']

/** 1200 → "1,200 元"（金額是整數元，見 docs/04） */
export function formatMoney(value: number): string {
  return `${value.toLocaleString('zh-TW')} 元`
}

/** ("2026-11-20", "19:00", "21:00") → "11/20（五）19:00–21:00" */
export function formatSlot(date: string, startTime: string, endTime: string): string {
  const [, m, d] = date.split('-').map(Number)
  // 日期字串本身沒有時區，用 UTC 取星期才不會因本機時區差一天
  const weekday = WEEKDAYS[new Date(`${date}T00:00:00Z`).getUTCDay()]
  return `${m}/${d}（${weekday}）${startTime}–${endTime}`
}

/** ISO 8601 時間戳 → "11/20 17:00"，一律以 Asia/Taipei 顯示（BR-15） */
export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat('zh-TW', {
    timeZone: 'Asia/Taipei',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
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
