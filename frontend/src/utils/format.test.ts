import { afterEach, describe, expect, it, vi } from 'vitest'
import { addDays, formatDateTime, formatDay, formatMoney, formatSlot, taipeiToday } from './format'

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
