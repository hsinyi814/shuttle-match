import { describe, expect, it } from 'vitest'
import { ApiError, errorMessage } from './errors'

const apiError = (code: string, message = '後端訊息', status = 409) => new ApiError(status, { code, message, details: {} })

describe('errorMessage', () => {
  it('S-09 的六個錯誤碼都有中文提示', () => {
    expect(errorMessage(apiError('CREDIT_TOO_LOW'))).toBe('信譽分數過低，暫時不能預約或報名')
    expect(errorMessage(apiError('INVITATION_CLOSED'))).toBe('這場邀約已不開放報名')
    expect(errorMessage(apiError('ALREADY_JOINED'))).toBe('你已經報名了')
    expect(errorMessage(apiError('INVITATION_FULL'))).toBe('人數已滿')
    expect(errorMessage(apiError('LEVEL_NOT_ALLOWED'))).toBe('你的分級不在這場邀約接受的範圍內')
    expect(errorMessage(apiError('HOST_CANNOT_LEAVE'))).toBe('發起人不能退出，只能取消邀約單')
  })

  it('沒有對照的錯誤碼改用後端的 message', () => {
    expect(errorMessage(apiError('SOMETHING_NEW', '後端說的話'))).toBe('後端說的話')
  })

  it('不是 ApiError（例如網路錯誤）顯示通用訊息', () => {
    expect(errorMessage(new TypeError('Failed to fetch'))).toBe('發生未知錯誤，請稍後再試')
    expect(errorMessage(undefined)).toBe('發生未知錯誤，請稍後再試')
  })
})

describe('ApiError', () => {
  it('保留狀態碼、錯誤碼與 details；沒有 details 時給空物件', () => {
    const e = new ApiError(422, { code: 'VALIDATION_ERROR', message: '輸入格式或值不符', details: undefined as never })
    expect(e.status).toBe(422)
    expect(e.code).toBe('VALIDATION_ERROR')
    expect(e.message).toBe('輸入格式或值不符')
    expect(e.details).toEqual({})
  })
})
