import { ApiError } from '../api/errors'

/**
 * 把後端 VALIDATION_ERROR 的 details.fields（[{ field, message }]，docs/04）轉成 antd form.setFields 的格式。
 * 只保留表單上有的欄位；不是 VALIDATION_ERROR、格式不符或沒有符合的欄位時回傳空陣列，
 * 畫面再改用 message.error 顯示總訊息。
 */
export function fieldErrors<F extends string>(e: unknown, formFields: readonly F[]): { name: F; errors: string[] }[] {
  if (!(e instanceof ApiError) || e.code !== 'VALIDATION_ERROR' || !Array.isArray(e.details.fields)) return []
  return (e.details.fields as { field?: unknown; message?: unknown }[]).flatMap((f) =>
    typeof f?.field === 'string' && formFields.includes(f.field as F) && typeof f.message === 'string'
      ? [{ name: f.field as F, errors: [f.message] }]
      : [],
  )
}
