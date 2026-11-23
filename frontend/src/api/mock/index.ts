// mock 資料取自 docs/04-api.md 第 5 章，並擴充成「有狀態」：報名、預約、取消會真的改變資料，
// 重新整理頁面會重置。後端完成後把 VITE_USE_MOCK 設為 false 即可切換成真的 API。
//
// 測試帳號（密碼隨意，填 wrong 會回 INVALID_CREDENTIALS）：
//   owner   球場方     admin  管理員      其他帳號  球友 Ann
//   pending 回 ACCOUNT_PENDING    banned 回 ACCOUNT_SUSPENDED
import { ApiError } from '../errors'
import { addDays, taipeiToday } from '../../utils/format'
import type {
  AttendanceMark,
  CreditInfo,
  InvitationAttendanceResult,
  InvitationDetail,
  InvitationStatus,
  InvitationSummary,
  Level,
  LoginResponse,
  PayStatus,
  Reservation,
  ReservationAttendanceResult,
  ReservationStatus,
  Role,
  Slot,
  User,
  UserStatus,
  VenueDetail,
  VenueListItem,
} from '../types'

const delay = (ms = 250) => new Promise((r) => setTimeout(r, ms))

const STATUS: Record<string, number> = {
  AUTH_REQUIRED: 401, INVALID_CREDENTIALS: 401, ACCOUNT_EXISTS: 409, ACCOUNT_PENDING: 403,
  ACCOUNT_SUSPENDED: 403, FORBIDDEN: 403, NOT_FOUND: 404, SLOT_TAKEN: 409, SLOT_NOT_OPEN: 409,
  RESERVATION_NOT_ACTIVE: 409, RESERVATION_HAS_LOCKED_INVITATION: 409, INVITATION_EXISTS: 409,
  INVITATION_CLOSED: 409, INVITATION_FULL: 409, ALREADY_JOINED: 409, LEVEL_NOT_ALLOWED: 403,
  HOST_CANNOT_LEAVE: 409, INVITATION_LOCKED: 409, ATTENDANCE_NOT_ALLOWED_YET: 409,
  ALREADY_CONFIRMED: 409, CREDIT_TOO_LOW: 403, LEVEL_EXISTS: 409, LEVEL_IN_USE: 409,
}

function fail(code: string): never {
  throw new ApiError(STATUS[code] ?? 400, { code, message: code, details: {} })
}

type Query = Record<string, string | number | undefined>
interface Ctx {
  ids: number[] // 路徑中依序出現的數字 id
  body: unknown
  query: Query
}
type Handler = (c: Ctx) => unknown

const page = <T>(items: T[]) => ({ items, page: 1, page_size: 20, total: items.length })
const pad = (n: number) => String(n).padStart(2, '0')

// ── 登入身分（讀取 AuthContext 存的 session，key 與 AuthContext.tsx 的 USER_KEY 相同）──
function sessionRole(): Role {
  try {
    const raw = localStorage.getItem('session_user')
    return raw ? (JSON.parse(raw) as { role: Role }).role : 'player'
  } catch {
    return 'player'
  }
}

// ── 資料 ──
const levels: Level[] = [
  { id: 1, name: '新手', description: '剛開始接觸羽球', sort_order: 1 },
  { id: 2, name: '初階', description: '能穩定對打', sort_order: 2 },
  { id: 3, name: '中階', description: '具備基本戰術', sort_order: 3 },
  { id: 4, name: '中高階', description: '攻守轉換熟練', sort_order: 4 },
  { id: 5, name: '高階', description: '比賽等級', sort_order: 5 },
]
const levelName = (id: number) => levels.find((l) => l.id === id)?.name ?? ''

const users: User[] = [
  { id: 7, account: 'ann', nickname: 'Ann', role: 'player', status: 'active', level_id: 3, credit_score: 85 },
  { id: 9, account: 'bob', nickname: 'Bob', role: 'player', status: 'active', level_id: 2, credit_score: 100 },
  { id: 11, account: 'cat', nickname: 'Cat', role: 'player', status: 'active', level_id: 3, credit_score: 80 },
  { id: 12, account: 'dan', nickname: 'Dan', role: 'player', status: 'active', level_id: 1, credit_score: 100 },
  { id: 13, account: 'eve', nickname: 'Eve', role: 'player', status: 'active', level_id: 5, credit_score: 100 },
  { id: 2, account: 'owner', nickname: '示範球場方', role: 'venue_owner', status: 'active', level_id: null, credit_score: 100 },
  { id: 20, account: 'newowner', nickname: '新球場方', role: 'venue_owner', status: 'pending', level_id: null, credit_score: 100 },
  { id: 1, account: 'admin', nickname: '管理員', role: 'admin', status: 'active', level_id: null, credit_score: 100 },
]
const ME = 7
const userById = (id: number) => users.find((u) => u.id === id)
const currentUser = (): User => {
  const role = sessionRole()
  return role === 'player' ? users[0] : (users.find((u) => u.role === role) as User)
}

interface MockVenue { id: number; name: string; address: string; latitude: number; longitude: number; open_hours: string | null; phone: string | null; distance_km: number }
interface MockCourt { id: number; venue_id: number; court_no: string; floor_type: string | null; status: 'active' | 'closed' }
interface MockSlot { id: number; court_id: number; date: string; start_time: string; end_time: string; price: number; status: 'open' | 'booked' | 'closed' }

const venues: MockVenue[] = [
  { id: 3, name: '示範羽球館', address: '桃園市示範路 1 號', latitude: 24.9651, longitude: 121.191, open_hours: '09:00-22:00', phone: '03-1234567', distance_km: 0.5 },
  { id: 4, name: '北區運動中心', address: '桃園市北區路 88 號', latitude: 25.01, longitude: 121.22, open_hours: '08:00-21:00', phone: '03-7654321', distance_km: 3.2 },
]
const courts: MockCourt[] = [
  { id: 10, venue_id: 3, court_no: 'A1', floor_type: '木地板', status: 'active' },
  { id: 11, venue_id: 3, court_no: 'A2', floor_type: 'PU', status: 'active' },
  { id: 12, venue_id: 4, court_no: 'B1', floor_type: 'PU', status: 'active' },
]
// 時段日期相對於「今天（Asia/Taipei）」，避免 mock 日期過期後畫面變空
const dayFromNow = (n: number) => addDays(taipeiToday(), n)
const slots: MockSlot[] = [
  { id: 45, court_id: 10, date: dayFromNow(2), start_time: '19:00', end_time: '21:00', price: 1200, status: 'booked' },
  { id: 46, court_id: 10, date: dayFromNow(2), start_time: '21:00', end_time: '23:00', price: 900, status: 'open' },
  { id: 47, court_id: 11, date: dayFromNow(3), start_time: '09:00', end_time: '11:00', price: 600, status: 'booked' },
  { id: 48, court_id: 11, date: dayFromNow(3), start_time: '19:00', end_time: '21:00', price: 1500, status: 'booked' },
  { id: 49, court_id: 12, date: dayFromNow(4), start_time: '10:00', end_time: '12:00', price: 800, status: 'booked' },
  { id: 50, court_id: 10, date: dayFromNow(4), start_time: '19:00', end_time: '21:00', price: 1000, status: 'booked' },
  { id: 51, court_id: 12, date: dayFromNow(5), start_time: '14:00', end_time: '16:00', price: 1200, status: 'booked' },
  { id: 52, court_id: 11, date: dayFromNow(6), start_time: '19:00', end_time: '21:00', price: 1100, status: 'open' },
  { id: 53, court_id: 12, date: dayFromNow(4), start_time: '14:00', end_time: '16:00', price: 800, status: 'open' },
  { id: 54, court_id: 10, date: dayFromNow(0), start_time: '19:00', end_time: '21:00', price: 1000, status: 'open' },
  { id: 55, court_id: 11, date: dayFromNow(0), start_time: '21:00', end_time: '23:00', price: 800, status: 'open' },
  { id: 56, court_id: 11, date: dayFromNow(1), start_time: '19:00', end_time: '21:00', price: 1100, status: 'open' },
  // 57：已關閉（S-13 用 status=all 才看得到，可重新開放）
  { id: 57, court_id: 10, date: dayFromNow(1), start_time: '21:00', end_time: '23:00', price: 900, status: 'closed' },
]
let nextVenue = 5, nextCourt = 13, nextSlot = 60

const courtOf = (id: number) => courts.find((c) => c.id === id) as MockCourt
const venueOf = (id: number) => venues.find((v) => v.id === id) as MockVenue
const slotOf = (id: number) => slots.find((s) => s.id === id)
const slotOut = (s: MockSlot): Slot => ({
  id: s.id, court_id: s.court_id, court_no: courtOf(s.court_id).court_no, date: s.date,
  start_time: s.start_time, end_time: s.end_time, price: s.price, status: s.status,
})
const venueDetail = (v: MockVenue): VenueDetail => ({
  id: v.id, name: v.name, address: v.address, latitude: v.latitude, longitude: v.longitude,
  open_hours: v.open_hours, phone: v.phone,
  courts: courts.filter((c) => c.venue_id === v.id).map(({ id, court_no, floor_type, status }) => ({ id, court_no, floor_type, status })),
})
const venueListItem = (v: MockVenue, withDistance: boolean): VenueListItem => {
  const prices = slots.filter((s) => courtOf(s.court_id).venue_id === v.id && s.status === 'open').map((s) => s.price)
  const item: VenueListItem = {
    id: v.id, name: v.name, address: v.address, latitude: v.latitude, longitude: v.longitude,
    min_price: prices.length ? Math.min(...prices) : null,
  }
  if (withDistance) item.distance_km = v.distance_km
  return item
}

// 預約
interface MockReservation { id: number; mine: boolean; slot_id: number; status: ReservationStatus; pay_status: PayStatus; total_fee: number; invitation_id: number | null }
const reservations: MockReservation[] = [
  { id: 18, mine: true, slot_id: 45, status: 'active', pay_status: 'unpaid', total_fee: 1200, invitation_id: 12 },
  { id: 19, mine: true, slot_id: 47, status: 'active', pay_status: 'unpaid', total_fee: 600, invitation_id: null },
  { id: 20, mine: true, slot_id: 48, status: 'active', pay_status: 'paid', total_fee: 1500, invitation_id: 16 },
  { id: 21, mine: false, slot_id: 49, status: 'active', pay_status: 'unpaid', total_fee: 800, invitation_id: 13 },
  { id: 22, mine: false, slot_id: 50, status: 'active', pay_status: 'unpaid', total_fee: 1000, invitation_id: 14 },
  { id: 23, mine: false, slot_id: 51, status: 'active', pay_status: 'unpaid', total_fee: 1200, invitation_id: 15 },
]
let nextReservation = 24
const reservationOut = (r: MockReservation): Reservation => {
  const s = slotOf(r.slot_id) as MockSlot
  const c = courtOf(s.court_id)
  const v = venueOf(c.venue_id)
  return {
    id: r.id, status: r.status, pay_status: r.pay_status, total_fee: r.total_fee, invitation_id: r.invitation_id,
    slot: { id: s.id, date: s.date, start_time: s.start_time, end_time: s.end_time, court_no: c.court_no, venue: { id: v.id, name: v.name } },
  }
}
const reservationById = (id: number) => reservations.find((r) => r.id === id) ?? fail('NOT_FOUND')

// 邀約
interface MockParticipant { user_id: number; is_host: boolean; attend: 'registered' | 'attended' | 'no_show'; pay_status: PayStatus }
interface MockInvitation {
  id: number; title: string; status: InvitationStatus; reservation_id: number
  max_players: number; min_level_id: number; max_level_id: number
  participants: MockParticipant[]; locked_headcount: number | null
}
const p = (user_id: number, is_host = false): MockParticipant => ({ user_id, is_host, attend: 'registered', pay_status: 'unpaid' })
const invitations: MockInvitation[] = [
  // 12：我（Ann）發起，開放中
  { id: 12, title: '週五晚間零打', status: 'open', reservation_id: 18, max_players: 8, min_level_id: 2, max_level_id: 4, participants: [p(7, true), p(9), p(11)], locked_headcount: null },
  // 13：Bob 發起，我可以報名
  { id: 13, title: '週日早場零打', status: 'open', reservation_id: 21, max_players: 6, min_level_id: 1, max_level_id: 3, participants: [p(9, true), p(12)], locked_headcount: null },
  // 14：已額滿（報名會回 INVITATION_FULL）
  { id: 14, title: '週日晚間雙打', status: 'open', reservation_id: 22, max_players: 2, min_level_id: 1, max_level_id: 5, participants: [p(9, true), p(13)], locked_headcount: null },
  // 15：只收中高階以上（我是中階，報名會回 LEVEL_NOT_ALLOWED）
  { id: 15, title: '高手對打', status: 'open', reservation_id: 23, max_players: 6, min_level_id: 4, max_level_id: 5, participants: [p(13, true)], locked_headcount: null },
  // 16：我發起、已結算鎖定，可測試出席確認（S-10）
  { id: 16, title: '週六晚間零打', status: 'locked', reservation_id: 20, max_players: 6, min_level_id: 2, max_level_id: 4, participants: [p(7, true), p(9), p(11)], locked_headcount: 3 },
]
let nextInvitation = 17

const invReservation = (i: MockInvitation) => reservationById(i.reservation_id)
const invSlot = (i: MockInvitation) => slotOf(invReservation(i).slot_id) as MockSlot
const headcount = (i: MockInvitation) => (i.status === 'locked' || i.status === 'completed') && i.locked_headcount ? i.locked_headcount : i.participants.length
const perPerson = (i: MockInvitation) => Math.ceil(invReservation(i).total_fee / headcount(i))
const invSummary = (i: MockInvitation): InvitationSummary => {
  const s = invSlot(i)
  const c = courtOf(s.court_id)
  const v = venueOf(c.venue_id)
  const host = userById(i.participants.find((x) => x.is_host)?.user_id ?? 0)
  const startHour = Number(s.start_time.slice(0, 2)) - 2
  return {
    id: i.id, title: i.title, status: i.status, venue: { id: v.id, name: v.name }, court_no: c.court_no,
    slot: { date: s.date, start_time: s.start_time, end_time: s.end_time },
    max_players: i.max_players, current_count: headcount(i),
    min_level: { id: i.min_level_id, name: levelName(i.min_level_id) },
    max_level: { id: i.max_level_id, name: levelName(i.max_level_id) },
    settle_at: `${s.date}T${pad(startHour)}:${s.start_time.slice(3)}:00+08:00`,
    total_fee: invReservation(i).total_fee, per_person_fee: perPerson(i), host: { nickname: host?.nickname ?? '' },
  }
}
const invDetail = (i: MockInvitation): InvitationDetail => {
  const mine = i.participants.find((x) => x.user_id === ME)
  return {
    ...invSummary(i),
    // 發起人另外看得到 user_id、attend_status、pay_status（docs/04 5.5，供 S-10）
    participants: i.participants.map((x) => ({
      nickname: userById(x.user_id)?.nickname ?? '', level: levelName(userById(x.user_id)?.level_id ?? 0) || null, is_host: x.is_host,
      ...(mine?.is_host ? { user_id: x.user_id, attend_status: x.attend, pay_status: x.pay_status } : {}),
    })),
    my_status: mine ? (mine.is_host ? 'host' : 'joined') : 'not_joined',
  }
}
const invById = (id: number) => invitations.find((i) => i.id === id) ?? fail('NOT_FOUND')

// points 是分數變動值：扣分為負數，admin_adjust 可正可負；reason 只有 admin_adjust 有值
const penalties: CreditInfo['penalties'] = [
  { id: 1, type: 'late_cancel', points: -10, reason: null, invitation_id: null, reservation_id: 18, created_at: '2026-11-19T10:00:00+08:00' },
  { id: 2, type: 'admin_adjust', points: 5, reason: '申訴成功', invitation_id: null, reservation_id: null, created_at: '2026-11-21T09:00:00+08:00' },
]
let nextPenalty = 3
const addPenalty = (userId: number, type: CreditInfo['penalties'][number]['type'], points: number, extra: { reservation_id?: number; reason?: string } = {}) => {
  const u = userById(userId)
  if (u) u.credit_score = Math.max(0, u.credit_score + points)
  if (userId === ME) {
    penalties.push({
      id: nextPenalty++, type, points, reason: extra.reason ?? null, invitation_id: null,
      reservation_id: extra.reservation_id ?? null, created_at: new Date().toISOString(),
    })
  }
}

// ── 路由：key 為「方法 路徑」，路徑中的數字 id 以 :id 代替 ──
const str = (v: unknown) => (typeof v === 'string' ? v : undefined)
const routes: Record<string, Handler> = {
  // 帳號
  'POST /auth/login': ({ body }) => {
    const { account, password } = body as { account: string; password: string }
    if (password === 'wrong') fail('INVALID_CREDENTIALS')
    if (account === 'pending') fail('ACCOUNT_PENDING')
    if (account === 'banned') fail('ACCOUNT_SUSPENDED')
    const u = users.find((x) => x.account === account && x.role !== 'player') ?? users[0]
    const res: LoginResponse = { access_token: 'mock-jwt-token', token_type: 'bearer', user: { id: u.id, nickname: u.nickname, role: u.role } }
    return res
  },
  'POST /auth/register': ({ body }) => {
    const b = body as { account: string; nickname: string; role: 'player' | 'venue_owner'; level_id?: number }
    if (users.some((u) => u.account === b.account)) fail('ACCOUNT_EXISTS')
    const u: User = {
      id: Math.max(...users.map((x) => x.id)) + 1, account: b.account, nickname: b.nickname, role: b.role,
      status: b.role === 'venue_owner' ? 'pending' : 'active', level_id: b.level_id ?? null, credit_score: 100,
    }
    users.push(u)
    return u
  },
  'GET /levels': () => levels,
  'GET /me': () => currentUser(),
  'PUT /me': ({ body }) => Object.assign(currentUser(), body as object),
  'GET /me/credit': () => ({ credit_score: users[0].credit_score, penalties }) satisfies CreditInfo,

  // 球場（球友）
  'GET /venues': ({ query }) => {
    const q = str(query.q)?.trim()
    const withDistance = query.lat !== undefined && query.lng !== undefined
    let list = venues.filter((v) => !q || v.name.includes(q) || v.address.includes(q))
    if (withDistance) list = [...list].sort((a, b) => a.distance_km - b.distance_km)
    return page(list.map((v) => venueListItem(v, withDistance)))
  },
  'GET /venues/:id': ({ ids }) => venueDetail(venues.find((v) => v.id === ids[0]) ?? fail('NOT_FOUND')),
  'GET /venues/:id/slots': ({ ids, query }) => {
    const date = str(query.date)
    const status = str(query.status) ?? 'open'
    if (!['open', 'booked', 'closed', 'all'].includes(status)) fail('VALIDATION_ERROR')
    // mock 的球場方擁有全部球場，所以只檢查角色
    if (status === 'all' && sessionRole() !== 'venue_owner') fail('FORBIDDEN')
    return slots
      .filter((s) => courtOf(s.court_id).venue_id === ids[0] && (status === 'all' || s.status === status) && (!date || s.date === date))
      .map(slotOut)
  },

  // 球場（球場方，S-12、S-13）
  'GET /me/venues': () => venues.map(venueDetail),
  'POST /venues': ({ body }) => {
    const b = body as Omit<MockVenue, 'id' | 'distance_km' | 'open_hours' | 'phone'> & { open_hours?: string | null; phone?: string | null }
    const v: MockVenue = { id: nextVenue++, ...b, open_hours: b.open_hours ?? null, phone: b.phone ?? null, distance_km: 1 }
    venues.push(v)
    return venueDetail(v)
  },
  'PUT /venues/:id': ({ ids, body }) => {
    const v = venues.find((x) => x.id === ids[0]) ?? fail('NOT_FOUND')
    Object.assign(v, body as object)
    return venueDetail(v)
  },
  'POST /venues/:id/courts': ({ ids, body }) => {
    const b = body as { court_no: string; floor_type?: string | null; status?: 'active' | 'closed' }
    const c: MockCourt = { id: nextCourt++, venue_id: ids[0], court_no: b.court_no, floor_type: b.floor_type ?? null, status: b.status ?? 'active' }
    courts.push(c)
    return { id: c.id, court_no: c.court_no, floor_type: c.floor_type, status: c.status }
  },
  'PUT /courts/:id': ({ ids, body }) => {
    const c = courts.find((x) => x.id === ids[0]) ?? fail('NOT_FOUND')
    Object.assign(c, body as object)
    return { id: c.id, court_no: c.court_no, floor_type: c.floor_type, status: c.status }
  },
  'POST /courts/:id/slots': ({ ids, body }) => {
    const b = body as { date: string; start_time: string; end_time: string; price: number }
    const s: MockSlot = { id: nextSlot++, court_id: ids[0], date: b.date, start_time: b.start_time, end_time: b.end_time, price: b.price, status: 'open' }
    slots.push(s)
    return slotOut(s)
  },
  'PUT /slots/:id': ({ ids, body }) => {
    const s = slotOf(ids[0]) ?? fail('NOT_FOUND')
    if (s.status === 'booked') fail('SLOT_TAKEN') // 已預約的時段不可修改
    Object.assign(s, body as object)
    return slotOut(s)
  },
  'DELETE /slots/:id': ({ ids }) => {
    const s = slotOf(ids[0]) ?? fail('NOT_FOUND')
    // 只能刪 open 的；曾被預約過的時段（含已取消）有預約紀錄參照，也不能刪
    if (s.status !== 'open' || reservations.some((r) => r.slot_id === s.id)) fail('SLOT_TAKEN')
    slots.splice(slots.indexOf(s), 1)
    return undefined
  },

  // 預約（球友）
  'POST /reservations': ({ body }) => {
    const s = slotOf((body as { slot_id: number }).slot_id) ?? fail('NOT_FOUND')
    if (s.status === 'booked') fail('SLOT_TAKEN')
    if (s.status === 'closed') fail('SLOT_NOT_OPEN')
    s.status = 'booked'
    const r: MockReservation = { id: nextReservation++, mine: true, slot_id: s.id, status: 'active', pay_status: 'unpaid', total_fee: s.price, invitation_id: null }
    reservations.push(r)
    return reservationOut(r)
  },
  'GET /me/reservations': () => page(reservations.filter((r) => r.mine).map(reservationOut)),
  'GET /reservations/:id': ({ ids }) => reservationOut(reservationById(ids[0])),
  'DELETE /reservations/:id': ({ ids }) => {
    const r = reservationById(ids[0])
    if (r.status !== 'active') fail('RESERVATION_NOT_ACTIVE')
    const inv = invitations.find((i) => i.id === r.invitation_id)
    if (inv?.status === 'locked') fail('RESERVATION_HAS_LOCKED_INVITATION')
    if (inv?.status === 'open') inv.status = 'cancelled'
    const s = slotOf(r.slot_id) as MockSlot
    const lateCancel = new Date(`${s.date}T${s.start_time}:00+08:00`).getTime() - Date.now() < 24 * 3600 * 1000
    r.status = 'cancelled'
    s.status = 'open'
    if (lateCancel && r.mine) addPenalty(ME, 'late_cancel', -10, { reservation_id: r.id })
    // penalty_points 是正數，表示扣了幾分（docs/04 5.8）
    return { id: r.id, status: 'cancelled', late_cancel: lateCancel, penalty_points: lateCancel ? 10 : 0 }
  },

  // 預約（球場方，S-14）
  'GET /venue-owner/reservations': ({ query }) => {
    const venueId = query.venue_id !== undefined ? Number(query.venue_id) : undefined
    const date = str(query.date)
    const status = str(query.status)
    return page(
      reservations
        .filter((r) => {
          const s = slotOf(r.slot_id) as MockSlot
          return (!venueId || courtOf(s.court_id).venue_id === venueId) && (!date || s.date === date) && (!status || r.status === status)
        })
        .map(reservationOut),
    )
  },
  'PATCH /reservations/:id/pay-status': ({ ids, body }) => {
    const r = reservationById(ids[0])
    r.pay_status = (body as { pay_status: PayStatus }).pay_status
    return reservationOut(r)
  },
  'PATCH /reservations/:id/attendance': ({ ids, body }) => {
    const r = reservationById(ids[0])
    const result = (body as { result: 'attended' | 'no_show' }).result
    r.status = result === 'attended' ? 'completed' : 'no_show'
    const out: ReservationAttendanceResult = {
      id: r.id, status: r.status as 'completed' | 'no_show',
      penalty: result === 'no_show' ? { type: 'host_no_show', points: 20 } : null,
    }
    return out
  },

  // 邀約
  'POST /invitations': ({ body }) => {
    const b = body as { reservation_id: number; title: string; max_players: number; min_level_id: number; max_level_id: number }
    const r = reservationById(b.reservation_id)
    if (!r.mine) fail('FORBIDDEN')
    if (r.status !== 'active') fail('RESERVATION_NOT_ACTIVE')
    if (r.invitation_id !== null) fail('INVITATION_EXISTS')
    const i: MockInvitation = {
      id: nextInvitation++, title: b.title, status: 'open', reservation_id: r.id, max_players: b.max_players,
      min_level_id: b.min_level_id, max_level_id: b.max_level_id, participants: [p(ME, true)], locked_headcount: null,
    }
    invitations.push(i)
    r.invitation_id = i.id
    return invSummary(i)
  },
  'GET /invitations': ({ query }) => {
    const date = str(query.date)
    const levelId = query.level_id !== undefined ? Number(query.level_id) : undefined
    const nearest = query.lat !== undefined && query.lng !== undefined
    const list = invitations.filter((i) => {
      const s = invSlot(i)
      return i.status === 'open' && (!date || s.date === date) && (!levelId || (i.min_level_id <= levelId && levelId <= i.max_level_id))
    })
    const distance = (i: MockInvitation) => venueOf(courtOf(invSlot(i).court_id).venue_id).distance_km
    if (nearest) list.sort((a, b) => distance(a) - distance(b))
    return page(list.map(invSummary))
  },
  'GET /me/invitations': () => page(invitations.filter((i) => i.participants.some((x) => x.user_id === ME)).map(invSummary)),
  'GET /invitations/:id': ({ ids }) => invDetail(invById(ids[0])),
  'POST /invitations/:id/join': ({ ids }) => {
    const i = invById(ids[0])
    if (users[0].credit_score < 60) fail('CREDIT_TOO_LOW')
    if (i.status !== 'open') fail('INVITATION_CLOSED')
    if (i.participants.some((x) => x.user_id === ME)) fail('ALREADY_JOINED')
    if (i.participants.length >= i.max_players) fail('INVITATION_FULL')
    const level = users[0].level_id // 尚未自評（null）或不在範圍內，都回 LEVEL_NOT_ALLOWED
    if (level === null || level < i.min_level_id || level > i.max_level_id) fail('LEVEL_NOT_ALLOWED')
    i.participants.push(p(ME))
    return { id: i.id, current_count: i.participants.length, per_person_fee: perPerson(i), my_status: 'joined' }
  },
  'DELETE /invitations/:id/join': ({ ids }) => {
    const i = invById(ids[0])
    if (i.status !== 'open') fail('INVITATION_LOCKED')
    const mine = i.participants.find((x) => x.user_id === ME)
    if (mine?.is_host) fail('HOST_CANNOT_LEAVE')
    i.participants = i.participants.filter((x) => x.user_id !== ME)
    return undefined
  },
  'POST /invitations/:id/cancel': ({ ids }) => {
    const i = invById(ids[0])
    if (!i.participants.some((x) => x.user_id === ME && x.is_host)) fail('FORBIDDEN')
    if (i.status !== 'open') fail('INVITATION_LOCKED')
    i.status = 'cancelled' // 預約的 invitation_id 保留：取消後不能再對同一筆預約發起邀約
    return invSummary(i)
  },
  'POST /invitations/:id/attendance': ({ ids, body }) => {
    const i = invById(ids[0])
    if (!i.participants.some((x) => x.user_id === ME && x.is_host)) fail('FORBIDDEN')
    if (i.status === 'completed') fail('ALREADY_CONFIRMED')
    if (i.status !== 'locked') fail('ATTENDANCE_NOT_ALLOWED_YET')
    const marks = (body as { marks: AttendanceMark[] }).marks
    marks.forEach((m) => {
      const part = i.participants.find((x) => x.user_id === m.user_id)
      if (part) part.attend = m.result
    })
    i.status = 'completed'
    const out: InvitationAttendanceResult = {
      status: 'completed',
      penalties: marks.filter((m) => m.result === 'no_show').map((m) => ({ user_id: m.user_id, type: 'participant_no_show', points: 10 })),
    }
    return out
  },
  'PATCH /invitations/:id/participants/:id/pay-status': ({ ids, body }) => {
    const pay_status = (body as { pay_status: PayStatus }).pay_status
    const part = invById(ids[0]).participants.find((x) => x.user_id === ids[1]) ?? fail('NOT_FOUND')
    part.pay_status = pay_status
    return { invitation_id: ids[0], user_id: ids[1], pay_status }
  },
  'POST /admin/invitations/:id/settle': ({ ids }) => {
    const i = invById(ids[0])
    if (i.status === 'open') {
      i.status = 'locked'
      i.locked_headcount = i.participants.length
    }
    return { id: i.id, status: 'locked', locked_headcount: i.locked_headcount, locked_at: new Date().toISOString(), per_person_fee: perPerson(i) }
  },

  // 管理員（S-15 到 S-17）
  'GET /admin/users': ({ query }) => {
    const q = str(query.q)?.trim()
    return page(
      users.filter(
        (u) =>
          (!query.role || u.role === query.role) &&
          (!query.status || u.status === query.status) &&
          (!q || u.nickname.includes(q) || u.account.includes(q)),
      ),
    )
  },
  'PUT /admin/users/:id/status': ({ ids, body }) => {
    const u = userById(ids[0]) ?? fail('NOT_FOUND')
    u.status = (body as { status: UserStatus }).status
    return u
  },
  'POST /admin/users/:id/credit-adjust': ({ ids, body }) => {
    const u = userById(ids[0]) ?? fail('NOT_FOUND')
    const b = body as { delta: number; reason: string }
    addPenalty(u.id, 'admin_adjust', b.delta, { reason: b.reason })
    return u
  },
  'POST /admin/levels': ({ body }) => {
    const b = body as Omit<Level, 'id'>
    if (levels.some((x) => x.name === b.name || x.sort_order === b.sort_order)) fail('LEVEL_EXISTS')
    const l: Level = { id: Math.max(...levels.map((x) => x.id)) + 1, ...(body as Omit<Level, 'id'>) }
    levels.push(l)
    return l
  },
  'PUT /admin/levels/:id': ({ ids, body }) => {
    const b = body as Omit<Level, 'id'>
    if (levels.some((x) => x.id !== ids[0] && (x.name === b.name || x.sort_order === b.sort_order))) fail('LEVEL_EXISTS')
    return Object.assign(levels.find((l) => l.id === ids[0]) ?? fail('NOT_FOUND'), b)
  },
  'DELETE /admin/levels/:id': ({ ids }) => {
    const idx = levels.findIndex((l) => l.id === ids[0])
    if (idx < 0) fail('NOT_FOUND')
    // 有使用者或邀約單使用中的分級不可刪除
    const inUse = users.some((u) => u.level_id === ids[0]) || invitations.some((i) => i.min_level_id === ids[0] || i.max_level_id === ids[0])
    if (inUse) fail('LEVEL_IN_USE')
    levels.splice(idx, 1)
    return undefined
  },
}

export async function mockRequest<T>(method: string, path: string, body?: unknown, query: Query = {}): Promise<T> {
  await delay()
  const key = `${method} ${path.replace(/\/\d+/g, '/:id')}`
  const handler = routes[key]
  if (!handler) {
    throw new ApiError(404, { code: 'NOT_FOUND', message: `mock 尚未提供 ${key}`, details: {} })
  }
  const ids = [...path.matchAll(/\/(\d+)/g)].map((m) => Number(m[1]))
  // 回傳深拷貝，避免畫面直接改到 mock 的資料
  const result = handler({ ids, body, query })
  return (result === undefined ? undefined : JSON.parse(JSON.stringify(result))) as T
}
