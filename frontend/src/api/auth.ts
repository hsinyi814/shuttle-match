import { get, post, put } from './client'
import type { CreditInfo, Level, LoginResponse, User } from './types'

export const login = (account: string, password: string) =>
  post<LoginResponse>('/auth/login', { account, password })

export const register = (body: {
  account: string
  password: string
  nickname: string
  role: 'player' | 'venue_owner'
  level_id?: number
}) => post<User>('/auth/register', body)

export const getLevels = () => get<Level[]>('/levels')
export const getMe = () => get<User>('/me')
export const updateMe = (body: { nickname?: string; level_id?: number }) => put<User>('/me', body)
export const getCredit = () => get<CreditInfo>('/me/credit')
