import { ApiError } from './errors'
import { mockRequest } from './mock'
import type { ApiErrorBody } from './types'

const BASE = import.meta.env.VITE_API_BASE ?? '/api/v1'
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'
export const TOKEN_KEY = 'access_token'

export type Query = Record<string, string | number | undefined>

export async function request<T>(
  method: string,
  path: string,
  options: { query?: Query; body?: unknown } = {},
): Promise<T> {
  if (USE_MOCK) return mockRequest<T>(method, path, options.body, options.query)

  const qs = new URLSearchParams()
  Object.entries(options.query ?? {}).forEach(([k, v]) => {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  })
  const query = qs.toString()
  const url = `${BASE}${path}${query ? `?${query}` : ''}`

  const headers: Record<string, string> = {}
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(url, {
    method,
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  })
  if (res.status === 204) return undefined as T

  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const body: ApiErrorBody = data?.code
      ? data
      : { code: 'HTTP_ERROR', message: res.statusText, details: {} }
    throw new ApiError(res.status, body)
  }
  return data as T
}

export const get = <T>(path: string, query?: Query) => request<T>('GET', path, { query })
export const post = <T>(path: string, body?: unknown) => request<T>('POST', path, { body })
export const put = <T>(path: string, body?: unknown) => request<T>('PUT', path, { body })
export const patch = <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body })
export const del = <T>(path: string) => request<T>('DELETE', path)
