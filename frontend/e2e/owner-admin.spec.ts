import { expect, test } from '@playwright/test'
import { formatDay } from '../src/utils/format'
import {
  SEED,
  api,
  apiLogin,
  confirmPopover,
  content,
  expectToast,
  findOpenSlot,
  loginUI,
  pickDate,
  registerOwner,
  registerPlayer,
  taipeiDate,
  uniq,
} from './helpers'

test.describe('球場方', () => {
  test('S-13 新增時段、調價、刪除', async ({ page }) => {
    const date = taipeiDate(13)
    // 開始時間帶隨機分鐘，避免和之前留下的時段重複（同場地、同日、同開始時間回 SLOT_EXISTS）
    const minute = String(Math.floor(Math.random() * 59)).padStart(2, '0')
    const start = `06:${minute}`

    await loginUI(page, SEED.owner.account, SEED.owner.password)
    await page.goto('/owner/slots')
    await page.getByLabel('日期').fill(date)
    await expect(content(page)).toContainText(`新增 ${formatDay(date)} 的時段`)

    await page.locator('#start_time').fill(start)
    await page.locator('#end_time').fill('07:00')
    await page.locator('#price').fill('500')
    await page.getByRole('button', { name: '新增時段' }).click()
    await expectToast(page, '已新增時段')

    const row = content(page).locator('.ant-list-item', { hasText: new RegExp(`^${start}–07:00`) })
    await expect(row).toContainText('500 元')
    await row.getByRole('button', { name: /調\s*價/ }).click()
    await page.getByLabel('新價格').fill('650')
    await row.getByRole('button', { name: /儲\s*存/ }).click()
    await expectToast(page, '已調整價格')
    await expect(row).toContainText('650 元')

    await row.getByRole('button', { name: /刪\s*除/ }).click()
    await confirmPopover(page)
    await expectToast(page, '已刪除時段')
    await expect(row).toHaveCount(0)
  })

  test('S-14 看到球友的預約並標記已付款', async ({ page }) => {
    const player = await registerPlayer(3)
    const slot = await findOpenSlot()
    await api(player.token, 'POST', '/reservations', { slot_id: slot.id })

    await loginUI(page, SEED.owner.account, SEED.owner.password)
    await page.goto('/owner/reservations')
    await pickDate(page, '全部日期', slot.date)
    const card = content(page)
      .locator('.ant-card', { hasText: `${slot.start_time}–${slot.end_time}` })
      .filter({ hasText: slot.venueName })
      .filter({ hasText: `場地 ${slot.court_no}` })
      .filter({ hasText: '有效' })
    await expect(card).toHaveCount(1)
    await expect(card).toContainText('開打後可確認到場')

    await card.getByRole('button', { name: '標記已付款' }).click()
    await expectToast(page, '已更新付款狀態')
    await expect(card.getByRole('button', { name: '改回未付款' })).toBeVisible()
  })
})

test.describe('管理員', () => {
  test.beforeEach(async ({ page }) => {
    await loginUI(page, SEED.admin.account, SEED.admin.password)
  })

  test('S-15 核准球場方後才能登入', async ({ page }) => {
    const owner = await registerOwner()
    await expect(apiLogin(owner.account, owner.password)).rejects.toThrow(/ACCOUNT_PENDING/)

    await page.goto('/admin/owners')
    const row = content(page).locator('.ant-list-item', { hasText: owner.account })
    await row.getByRole('button', { name: /核\s*准/ }).click()
    await expectToast(page, `已核准 ${owner.nickname}`)
    await expect(row).toHaveCount(0)

    expect(await apiLogin(owner.account, owner.password)).toBeTruthy()
  })

  test('S-16 停權後不能登入，解除停權後恢復', async ({ page }) => {
    const player = await registerPlayer(2)

    await page.goto('/admin/users')
    await page.getByLabel('搜尋帳號或暱稱').fill(player.account)
    await page.getByLabel('搜尋帳號或暱稱').press('Enter')
    const row = content(page).locator('.ant-list-item', { hasText: player.account })
    await expect(row).toContainText('正常')

    await row.getByRole('button', { name: /停\s*權/ }).click()
    await confirmPopover(page)
    await expectToast(page, `已停權 ${player.nickname}`)
    await expect(row).toContainText('已停權')
    await expect(apiLogin(player.account, player.password)).rejects.toThrow(/ACCOUNT_SUSPENDED/)

    await row.getByRole('button', { name: '解除停權' }).click()
    await expectToast(page, `已解除 ${player.nickname} 的停權`)
    await expect(row).toContainText('正常')
    expect(await apiLogin(player.account, player.password)).toBeTruthy()
  })

  test('S-17 新增、編輯、刪除分級；使用中的分級不能刪', async ({ page }) => {
    const name = uniq('E2E')
    await page.goto('/admin/levels')

    await page.getByLabel('名稱').fill(name)
    await page.getByRole('button', { name: '新增分級' }).click()
    await expectToast(page, `已新增分級「${name}」`)
    const row = content(page).locator('.ant-list-item', { hasText: name })
    await expect(row).toBeVisible()

    await row.getByRole('button', { name: /編\s*輯/ }).click()
    await page.getByLabel(/說明/).fill('E2E 測試用')
    await page.getByRole('button', { name: /儲\s*存/ }).click()
    await expectToast(page, `已更新分級「${name}」`)
    await expect(row).toContainText('E2E 測試用')

    // 種子球友使用中的分級（LEVEL_IN_USE）
    await content(page).locator('.ant-list-item', { hasText: /^\s*3\s*中階/ }).getByRole('button', { name: /刪\s*除/ }).click()
    await confirmPopover(page)
    await expectToast(page, '這個分級還有人使用，不能刪除')

    await row.getByRole('button', { name: /刪\s*除/ }).click()
    await confirmPopover(page)
    await expectToast(page, `已刪除分級「${name}」`)
    await expect(row).toHaveCount(0)
  })
})
