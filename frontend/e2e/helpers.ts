import { expect, test, type Browser, type Page } from '@playwright/test'

export const API = `${process.env.E2E_API_URL ?? 'http://localhost:8000'}/api/v1`

// 種子帳號（backend/app/seed.py）。球友一律在測試裡新註冊，不依賴種子球友目前的報名與信譽狀態
export const SEED = {
  admin: { account: 'admin', password: 'Admin2026' },
  owner: { account: 'owner1', password: 'Owner2026' },
}

const RUN = Date.now().toString(36).slice(-6)
let seq = 0
/** 這次執行內不重複的字串，例如帳號、邀約名稱 */
export const uniq = (prefix: string) => `${prefix}${RUN}${++seq}`

export interface Account {
  id: number
  account: string
  password: string
  nickname: string
  token: string
}

export async function api<T = unknown>(token: string | null, method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(API + path, {
    method,
    headers: {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const text = await res.text()
  if (!res.ok) throw new Error(`${method} ${path} → ${res.status} ${text}`)
  return (text ? JSON.parse(text) : undefined) as T
}

export async function apiLogin(account: string, password: string): Promise<string> {
  const res = await api<{ access_token: string }>(null, 'POST', '/auth/login', { account, password })
  return res.access_token
}

let adminToken: string | undefined
export const getAdminToken = async () => (adminToken ??= await apiLogin(SEED.admin.account, SEED.admin.password))

/** 分級的 id（依種子資料的排序：1 新手、2 初階、3 中階、4 中高階、5 高階） */
export async function levelIdOf(sortOrder: number): Promise<number> {
  const levels = await api<{ id: number; sort_order: number }[]>(null, 'GET', '/levels')
  const level = levels.find((l) => l.sort_order === sortOrder)
  if (!level) throw new Error(`找不到排序 ${sortOrder} 的分級`)
  return level.id
}

/** 註冊一位新球友並登入（API）；levelSort 是分級排序 */
export async function registerPlayer(levelSort: number, label = '球友'): Promise<Account> {
  const account = uniq('e2e')
  const password = 'e2e-pass-1234'
  const nickname = `${label}${account.slice(3)}`
  await api(null, 'POST', '/auth/register', { account, password, nickname, role: 'player', level_id: await levelIdOf(levelSort) })
  const token = await apiLogin(account, password)
  const me = await api<{ id: number }>(token, 'GET', '/me')
  return { id: me.id, account, password, nickname, token }
}

/** 註冊一位球場方（待審核，還不能登入） */
export async function registerOwner(): Promise<Omit<Account, 'token' | 'id'>> {
  const account = uniq('e2eo')
  const password = 'e2e-pass-1234'
  const nickname = `球場方${account.slice(4)}`
  await api(null, 'POST', '/auth/register', { account, password, nickname, role: 'venue_owner' })
  return { account, password, nickname }
}

export interface OpenSlot {
  id: number
  venueId: number
  venueName: string
  date: string
  start_time: string
  end_time: string
  court_no: string
  price: number
}

/** 今天起第 offsetDays 天的日期（YYYY-MM-DD，Asia/Taipei） */
export const taipeiDate = (offsetDays: number) =>
  new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(new Date(Date.now() + offsetDays * 86_400_000))

/** 從明天起找一個還開放的時段（API）。種子資料每次啟動後端都會補到明天起 14 天 */
export async function findOpenSlot(venueIds = [2, 1]): Promise<OpenSlot> {
  // 查時段要登入，用管理員的 token 查
  const token = await getAdminToken()
  for (let d = 1; d <= 14; d++) {
    const date = taipeiDate(d)
    for (const venueId of venueIds) {
      const slots = await api<(Omit<OpenSlot, 'venueId' | 'venueName'> & { status: string })[]>(
        token,
        'GET',
        `/venues/${venueId}/slots?date=${date}`,
      )
      const open = slots.find((s) => s.status === 'open')
      if (open) {
        const venue = await api<{ name: string }>(token, 'GET', `/venues/${venueId}`)
        return { id: open.id, date: open.date, start_time: open.start_time, end_time: open.end_time, court_no: open.court_no, price: open.price, venueId, venueName: venue.name }
      }
    }
  }
  throw new Error('未來 14 天都沒有開放的時段；可以重建資料庫：docker compose down -v 後再啟動')
}

/** 用 API 幫發起人預約一個時段並發起邀約，回傳邀約 id */
export async function createInvitation(
  host: Account,
  opts: { maxPlayers: number; minLevelSort: number; maxLevelSort: number; title?: string },
): Promise<{ invitationId: number; slot: OpenSlot }> {
  const slot = await findOpenSlot()
  const reservation = await api<{ id: number }>(host.token, 'POST', '/reservations', { slot_id: slot.id })
  const invitation = await api<{ id: number }>(host.token, 'POST', '/invitations', {
    reservation_id: reservation.id,
    title: opts.title ?? uniq('E2E 邀約 '),
    max_players: opts.maxPlayers,
    min_level_id: await levelIdOf(opts.minLevelSort),
    max_level_id: await levelIdOf(opts.maxLevelSort),
  })
  return { invitationId: invitation.id, slot }
}

/** 從 S-01 登入 */
export async function loginUI(page: Page, account: string, password: string) {
  await page.goto('/login')
  // 登入與註冊兩個分頁都在 DOM 裡，限定在第一個表單（登入）
  const form = page.locator('form').first()
  await form.getByLabel('帳號').fill(account)
  await form.getByLabel('密碼', { exact: true }).fill(password)
  await form.getByRole('button', { name: /登\s*入/ }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

/** 開一個獨立的瀏覽器分頁並登入（多位使用者同時操作時用） */
export async function pageAs(browser: Browser, account: string, password: string): Promise<Page> {
  const { baseURL, viewport, locale, timezoneId } = test.info().project.use
  const context = await browser.newContext({ baseURL, viewport, locale, timezoneId })
  const page = await context.newPage()
  await loginUI(page, account, password)
  return page
}

export const content = (page: Page) => page.locator('.ant-layout-content')

/** antd message 提示 */
export const expectToast = (page: Page, text: string | RegExp) =>
  expect(page.locator('.ant-message-notice', { hasText: text }).first()).toBeVisible()

/**
 * 按下剛打開的 Popconfirm 的「確定」。舊的 Popconfirm 隱藏後還留在 DOM 裡，關閉動畫期間也還沒加上 hidden，
 * 所以取最後一個（新打開的會加在最後面）
 */
export const confirmPopover = (page: Page) =>
  page.locator('.ant-popover:not(.ant-popover-hidden)').last().getByRole('button', { name: /確\s*定/ }).click()

/** antd DatePicker（輸入框是唯讀的）：打開日曆、必要時翻到下個月，點選日期 */
export async function pickDate(page: Page, placeholder: string, ymd: string) {
  await page.getByPlaceholder(placeholder).click()
  const panel = page.locator('.ant-picker-dropdown:not(.ant-picker-dropdown-hidden)')
  const cell = panel.locator(`td[title="${ymd}"]`)
  for (let i = 0; i < 3 && !(await cell.isVisible()); i++) await panel.locator('.ant-picker-header-next-btn').click()
  await cell.click()
}
