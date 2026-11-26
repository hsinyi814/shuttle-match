import { afterEach, describe, expect, it, vi } from 'vitest'
import { addDays, formatDateTime, formatDay, formatMoney, formatSlot, invitationDisplayStatus, taipeiToday } from './format'

describe('formatMoney', () => {
  it('整數元加上千分位', () => {
    expect(formatMoney(1200)).toBe('1,200 元')
    expect(formatMoney(400)).toBe('400 元')
    expect(formatMoney(0)).toBe('0 元')
  })
})

describe('formatDay / formatSlot', () => {
  it('顯示月/日與星期', () => {
    expect(formatDay('2026-11-20')).toBe('11/20（五）')
    expect(formatDay('2026-11-22')).toBe('11/22（日）')
    expect(formatDay('2027-01-01')).toBe('1/1（五）')
  })

  it('時段接在日期後面', () => {
    expect(formatSlot('2026-11-26', '19:00', '21:00')).toBe('11/26（四）19:00–21:00')
  })
})

describe('addDays', () => {
  it('可以跨月、跨年、遇到閏年', () => {
    expect(addDays('2026-11-30', 2)).toBe('2026-12-02')
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29')
    expect(addDays('2026-11-01', -1)).toBe('2026-10-31')
  })
})

describe('台北時區（BR-15）', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('formatDateTime 一律以 Asia/Taipei 顯示', () => {
    // 新版 Node（ICU 78）在日期與時間之間用細空格（U+2009），比對前把空白統一成一般空格
    const show = (iso: string) => formatDateTime(iso).replace(/\s/g, ' ')
    expect(show('2026-11-25T17:00:00+08:00')).toBe('11/25 17:00')
    // UTC 前一天 16:00 已是台北隔天 00:00
    expect(show('2026-11-24T16:00:00Z')).toBe('11/25 00:00')
  })

  it('taipeiToday 以台北日期為準，不看本機時區', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-23T16:30:00Z')) // 台北 11/24 00:30
    expect(taipeiToday()).toBe('2026-11-24')
    vi.setSystemTime(new Date('2026-11-23T15:59:00Z')) // 台北 11/23 23:59
    expect(taipeiToday()).toBe('2026-11-23')
  })
})

describe('invitationDisplayStatus（邀約標籤要顯示哪一種）', () => {
  const NOW = new Date('2026-11-25T10:00:00+08:00').getTime()
  const base = { max_players: 4, current_count: 2, settle_at: '2026-11-25T17:00:00+08:00' } // 結算時間還沒到
  const at = (over: Partial<Parameters<typeof invitationDisplayStatus>[0]>) =>
    invitationDisplayStatus({ status: 'open', ...base, ...over }, NOW)

  it('開放中、還有名額：開放報名', () => {
    expect(at({})).toBe('open')
  })

  it('開放中、人數已滿：已額滿（資料庫狀態仍是 open）', () => {
    expect(at({ current_count: 4 })).toBe('full')
  })

  it('已過結算時間但排程還沒跑：視同已結算，不管有沒有額滿', () => {
    expect(at({ settle_at: '2026-11-25T09:00:00+08:00' })).toBe('locked')
    expect(at({ settle_at: '2026-11-25T10:00:00+08:00', current_count: 4 })).toBe('locked') // 剛好到結算時間
  })

  it('已結算、已完成、已取消：照資料庫的狀態，額滿也不會變成已額滿', () => {
    for (const status of ['locked', 'completed', 'cancelled'] as const) {
      expect(at({ status, current_count: 4 })).toBe(status)
    }
  })
})
