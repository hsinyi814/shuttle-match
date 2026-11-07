// mock 資料取自 docs/04-api.md 第 5 章。後端完成後把 VITE_USE_MOCK 設為 false 即可切換。
import { ApiError } from '../errors'
import type {
  InvitationDetail,
  InvitationSummary,
  Level,
  LoginResponse,
  Reservation,
  Slot,
  User,
  VenueDetail,
  VenueListItem,
} from '../types'

const delay = (ms = 250) => new Promise((r) => setTimeout(r, ms))

const levels: Level[] = [
  { id: 1, name: '新手', description: '剛開始接觸羽球', sort_order: 1 },
  { id: 2, name: '初階', description: '能穩定對打', sort_order: 2 },
  { id: 3, name: '中階', description: '具備基本戰術', sort_order: 3 },
  { id: 4, name: '中高階', description: '攻守轉換熟練', sort_order: 4 },
  { id: 5, name: '高階', description: '比賽等級', sort_order: 5 },
]

const me: User = {
  id: 7, account: 'ann', nickname: 'Ann', role: 'player', status: 'active', level_id: 3, credit_score: 100,
}

const login: LoginResponse = {
  access_token: 'mock-jwt-token',
  token_type: 'bearer',
  user: { id: 7, nickname: 'Ann', role: 'player' },
}

const venue: VenueListItem = {
  id: 3, name: '示範羽球館', address: '桃園市示範路 1 號',
  latitude: 24.9651, longitude: 121.191, distance_km: 0.5, min_price: 300,
}

const venueDetail: VenueDetail = {
  id: 3, name: '示範羽球館', address: '桃園市示範路 1 號', latitude: 24.9651, longitude: 121.191,
  open_hours: '09:00-22:00', phone: '03-1234567',
  courts: [{ id: 10, court_no: 'A1', floor_type: '木地板', status: 'active' }],
}

const slots: Slot[] = [
  { id: 45, court_id: 10, court_no: 'A1', date: '2026-11-20', start_time: '19:00', end_time: '21:00', price: 1200, status: 'open' },
]

const reservation: Reservation = {
  id: 18, status: 'active', pay_status: 'unpaid', total_fee: 1200, invitation_id: null,
  slot: { id: 45, date: '2026-11-20', start_time: '19:00', end_time: '21:00', court_no: 'A1', venue: { id: 3, name: '示範羽球館' } },
}

const invitation: InvitationSummary = {
  id: 12, title: '週五晚間零打', status: 'open',
  venue: { id: 3, name: '示範羽球館' }, court_no: 'A1',
  slot: { date: '2026-11-20', start_time: '19:00', end_time: '21:00' },
  max_players: 8, current_count: 3,
  min_level: { id: 2, name: '初階' }, max_level: { id: 4, name: '中高階' },
  settle_at: '2026-11-20T17:00:00+08:00', total_fee: 1200, per_person_fee: 400,
  host: { nickname: 'Ann' },
}

const invitationDetail: InvitationDetail = {
  ...invitation,
  participants: [
    { nickname: 'Ann', level: '中階', is_host: true },
    { nickname: 'Bob', level: '初階', is_host: false },
  ],
  my_status: 'not_joined',
}

const page = <T,>(items: T[]) => ({ items, page: 1, page_size: 20, total: items.length })

// key 為「方法 路徑」，路徑中的數字 id 以 :id 代替
const routes: Record<string, (body: unknown) => unknown> = {
  'POST /auth/login': () => login,
  'POST /auth/register': () => me,
  'GET /levels': () => levels,
  'GET /me': () => me,
  'PUT /me': (b) => ({ ...me, ...(b as object) }),
  'GET /venues': () => page([venue]),
  'GET /venues/:id': () => venueDetail,
  'GET /venues/:id/slots': () => slots,
  'POST /reservations': () => reservation,
  'GET /me/reservations': () => page([reservation]),
  'DELETE /reservations/:id': () => ({ id: 18, status: 'cancelled', late_cancel: true, penalty_points: 10 }),
  'POST /invitations': (b) => ({ ...invitation, ...(b as object), current_count: 1, per_person_fee: 1200 }),
  'GET /invitations': () => page([invitation]),
  'GET /invitations/:id': () => invitationDetail,
  'POST /invitations/:id/join': () => ({ id: 12, current_count: 4, per_person_fee: 300, my_status: 'joined' }),
  'DELETE /invitations/:id/join': () => undefined,
  'POST /invitations/:id/cancel': () => ({ ...invitation, status: 'cancelled' }),
}

export async function mockRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  await delay()
  const key = `${method} ${path.replace(/\/\d+/g, '/:id')}`
  const handler = routes[key]
  if (!handler) {
    throw new ApiError(404, { code: 'NOT_FOUND', message: `mock 尚未提供 ${key}`, details: {} })
  }
  return handler(body) as T
}
