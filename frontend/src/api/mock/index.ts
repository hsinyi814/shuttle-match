// mock 資料的內容跟後端種子資料（backend/app/seed.py）一致：同樣的暱稱、三間球場、三場示範邀約，
// 並擴充成「有狀態」：報名、預約、取消會真的改變資料，重新整理頁面會重置。
// 後端完成後把 VITE_USE_MOCK 設為 false 即可切換成真的 API。
//
// 登入（密碼隨意，填 wrong 會回 INVALID_CREDENTIALS）：
//   owner1 或 owner  球場方 林老闆      admin  管理員      其他帳號  球友 小安（ann）
//   owner2 或 pending  回 ACCOUNT_PENDING      banned  回 ACCOUNT_SUSPENDED
// 和種子資料不同的地方（只有 mock 有，為了能點到這些情境）：
//   - 一場已額滿的邀約、一場已結算鎖定的邀約（可測出席確認）、一筆還沒發起邀約的預約、一個已關閉的時段
//   - 不管用哪個球友帳號登入，操作的都是小安（mock 只有一個「我」）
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
  { id: 7, account: 'ann', nickname: '小安', role: 'player', status: 'active', level_id: 3, credit_score: 100 },
  { id: 9, account: 'bob', nickname: '阿博', role: 'player', status: 'active', level_id: 2, credit_score: 100 },
  { id: 11, account: 'cat', nickname: '凱特', role: 'player', status: 'active', level_id: 5, credit_score: 100 },
  { id: 12, account: 'dan', nickname: '丹尼', role: 'player', status: 'active', level_id: 1, credit_score: 100 },
  { id: 13, account: 'eve', nickname: '小夏', role: 'player', status: 'active', level_id: 2, credit_score: 50 },
  { id: 2, account: 'owner1', nickname: '林老闆', role: 'venue_owner', status: 'active', level_id: null, credit_score: 100 },
  { id: 20, account: 'owner2', nickname: '新球場老闆', role: 'venue_owner', status: 'pending', level_id: null, credit_score: 100 },
  { id: 1, account: 'admin', nickname: '揪拍管理員', role: 'admin', status: 'active', level_id: null, credit_score: 100 },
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
  { id: 3, name: '飛羽運動館', address: '桃園市中壢區青埔路二段 88 號', latitude: 24.9651, longitude: 121.191, open_hours: '08:00-22:00', phone: '03-123-4567', distance_km: 0.5 },
  { id: 4, name: '拍拍羽球場', address: '桃園市桃園區中正路 120 號', latitude: 25.001, longitude: 121.204, open_hours: '09:00-23:00', phone: '03-765-4321', distance_km: 4.2 },
  { id: 5, name: '高手羽球館', address: '桃園市平鎮區中豐路 300 號', latitude: 24.944, longitude: 121.218, open_hours: '10:00-22:00', phone: '03-456-7890', distance_km: 3.6 },
]
const courts: MockCourt[] = [
  { id: 10, venue_id: 3, court_no: 'A1', floor_type: '木地板', status: 'active' },
  { id: 11, venue_id: 3, court_no: 'A2', floor_type: 'PU', status: 'active' },
  { id: 12, venue_id: 4, court_no: 'A1', floor_type: '木地板', status: 'active' },
  { id: 13, venue_id: 4, court_no: 'A2', floor_type: 'PU', status: 'active' },
  { id: 14, venue_id: 5, court_no: 'A1', floor_type: '木地板', status: 'active' },
  { id: 15, venue_id: 5, court_no: 'A2', floor_type: 'PU', status: 'active' },
]
// 時段跟種子資料一樣：從明天起 14 天，每個場地每天 10:00、14:00、19:00 三段；價格依球場。
// 日期相對於「今天（Asia/Taipei）」，避免 mock 日期過期後畫面變空。
const dayFromNow = (n: number) => addDays(taipeiToday(), n)
const SLOT_TIMES: [string, string][] = [['10:00', '12:00'], ['14:00', '16:00'], ['19:00', '21:00']]
const SLOT_DAYS = 14
const VENUE_PRICE: Record<number, number> = { 3: 900, 4: 700, 5: 1200 }
let slotSeq = 1
const slots: MockSlot[] = []
for (const c of courts) {
  for (let d = 1; d <= SLOT_DAYS; d++) {
    for (const [start_time, end_time] of SLOT_TIMES) {
      slots.push({ id: slotSeq++, court_id: c.id, date: dayFromNow(d), start_time, end_time, price: VENUE_PRICE[c.venue_id], status: 'open' })
    }
  }
}
const slotAt = (courtId: number, daysFromNow: number, start: string): MockSlot =>
  slots.find((x) => x.court_id === courtId && x.date === dayFromNow(daysFromNow) && x.start_time === start) as MockSlot
// 給示範預約用：標成已預約並回傳時段編號
const book = (courtId: number, daysFromNow: number, start: string): number => {
  const slot = slotAt(courtId, daysFromNow, start)
  slot.status = 'booked'
  return slot.id
}
// 只有 mock 有：一個已關閉的時段，S-13 可以練習「重新開放」
slotAt(10, 1, '14:00').status = 'closed'
let nextVenue = 6, nextCourt = 16, nextSlot = slotSeq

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
  // 種子資料的三場示範邀約各有一筆預約：小安（我）、阿博、凱特
  { id: 18, mine: true, slot_id: book(10, 1, '19:00'), status: 'active', pay_status: 'unpaid', total_fee: 900, invitation_id: 12 },
  { id: 19, mine: false, slot_id: book(13, 2, '10:00'), status: 'active', pay_status: 'unpaid', total_fee: 700, invitation_id: 13 },
  { id: 20, mine: false, slot_id: book(11, 3, '19:00'), status: 'active', pay_status: 'unpaid', total_fee: 900, invitation_id: 14 },
  // 只有 mock 有：我的已結算邀約（可測出席確認）、別人發起的額滿邀約、一筆還沒發起邀約的預約（可測 S-07）
  { id: 21, mine: true, slot_id: book(12, 4, '19:00'), status: 'active', pay_status: 'paid', total_fee: 700, invitation_id: 16 },
  { id: 22, mine: false, slot_id: book(14, 5, '19:00'), status: 'active', pay_status: 'unpaid', total_fee: 1200, invitation_id: 15 },
  { id: 23, mine: true, slot_id: book(15, 6, '10:00'), status: 'active', pay_status: 'unpaid', total_fee: 1200, invitation_id: null },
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
  // 12 到 14 跟種子資料一樣
  // 12：我（小安）發起，開放中，阿博與丹尼已報名
  { id: 12, title: '晚間零打', status: 'open', reservation_id: 18, max_players: 8, min_level_id: 1, max_level_id: 5, participants: [p(7, true), p(9), p(12)], locked_headcount: null },
  // 13：阿博發起，我可以報名
  { id: 13, title: '早場輕鬆打', status: 'open', reservation_id: 19, max_players: 6, min_level_id: 1, max_level_id: 3, participants: [p(9, true), p(12)], locked_headcount: null },
  // 14：只收中高階以上（我是中階，報名會回 LEVEL_NOT_ALLOWED）
  { id: 14, title: '高手對打', status: 'open', reservation_id: 20, max_players: 4, min_level_id: 4, max_level_id: 5, participants: [p(11, true)], locked_headcount: null },
  // 15、16 只有 mock 有
  // 15：已額滿（報名會回 INVITATION_FULL）
  { id: 15, title: '雙打對戰', status: 'open', reservation_id: 22, max_players: 2, min_level_id: 1, max_level_id: 5, participants: [p(9, true), p(13)], locked_headcount: null },
  // 16：我發起、已結算鎖定，可測試出席確認（S-10）
  { id: 16, title: '已結算的零打', status: 'locked', reservation_id: 21, max_players: 6, min_level_id: 1, max_level_id: 5, participants: [p(7, true), p(9), p(11)], locked_headcount: 3 },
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
const penalties: CreditInfo['penalties'] = [] // 種子資料沒有扣分紀錄；取消預約太晚、管理員調整信譽時才會出現
let nextPenalty = 1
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
    if (account === 'pending' || account === 'owner2') fail('ACCOUNT_PENDING')
    if (account === 'banned') fail('ACCOUNT_SUSPENDED')
    const key = account === 'owner' ? 'owner1' : account // 舊的 mock 帳號 owner 仍然可用
    const u = users.find((x) => x.account === key && x.role !== 'player') ?? users[0]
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
