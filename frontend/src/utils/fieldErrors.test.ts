import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/errors'
import { fieldErrors } from './fieldErrors'

const FIELDS = ['name', 'sort_order'] as const
const validation = (details: Record<string, unknown>) =>
  new ApiError(422, { code: 'VALIDATION_ERROR', message: '輸入格式或值不符', details })

describe('fieldErrors', () => {
  it('把 details.fields 轉成 form.setFields 的格式', () => {
    const e = validation({ fields: [{ field: 'name', message: '名稱必填' }, { field: 'sort_order', message: '要大於 0' }] })
    expect(fieldErrors(e, FIELDS)).toEqual([
      { name: 'name', errors: ['名稱必填'] },
      { name: 'sort_order', errors: ['要大於 0'] },
    ])
  })

  it('只保留表單上有的欄位', () => {
    const e = validation({ fields: [{ field: 'name', message: '名稱必填' }, { field: 'body', message: 'JSON 格式錯誤' }] })
    expect(fieldErrors(e, FIELDS)).toEqual([{ name: 'name', errors: ['名稱必填'] }])
  })

  it('格式不符的項目略過', () => {
    const e = validation({ fields: [{ field: 'name' }, { message: '沒有欄位' }, null, 'name', { field: 'name', message: 3 }] })
    expect(fieldErrors(e, FIELDS)).toEqual([])
  })

  it('不是 VALIDATION_ERROR 或沒有 details.fields 時回傳空陣列，畫面改用總訊息', () => {
    expect(fieldErrors(new ApiError(409, { code: 'LEVEL_EXISTS', message: '重複', details: {} }), FIELDS)).toEqual([])
    expect(fieldErrors(validation({}), FIELDS)).toEqual([])
    expect(fieldErrors(validation({ fields: 'name' }), FIELDS)).toEqual([])
    expect(fieldErrors(new Error('網路錯誤'), FIELDS)).toEqual([])
  })
})
