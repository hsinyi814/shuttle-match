import { del, get, post, put } from './client'
import type { Level, LevelInput, Page, Role, User, UserStatus } from './types'

// 管理員（S-15 到 S-17）
export const listUsers = (params: { role?: Role; status?: UserStatus; q?: string; page?: number } = {}) =>
  get<Page<User>>('/admin/users', params)
export const setUserStatus = (id: number, status: 'active' | 'suspended') =>
  put<User>(`/admin/users/${id}/status`, { status })
export const adjustCredit = (id: number, delta: number, reason: string) =>
  post<User>(`/admin/users/${id}/credit-adjust`, { delta, reason })

export const createLevel = (body: LevelInput) => post<Level>('/admin/levels', body)
export const updateLevel = (id: number, body: LevelInput) => put<Level>(`/admin/levels/${id}`, body)
export const deleteLevel = (id: number) => del<void>(`/admin/levels/${id}`)
