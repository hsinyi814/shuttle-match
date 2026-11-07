import { formatSlot } from '../utils/format'

interface Props {
  date: string // YYYY-MM-DD
  start_time: string // HH:MM
  end_time: string
}

/** 日期與時段顯示，例如「11/20（五）19:00–21:00」。欄位名稱與 API 一致。 */
export function SlotTime({ date, start_time, end_time }: Props) {
  return <span>{formatSlot(date, start_time, end_time)}</span>
}
