import { expect, test } from '@playwright/test'
import { formatDay, formatMoney } from '../src/utils/format'
import { content, expectToast, findOpenSlot, loginUI, pageAs, pickDate, registerPlayer, uniq } from './helpers'

// docs/02 主流程：S-03 首頁 → S-04 球場詳情 → S-05 預約確認 → S-06 我的預約 → S-07 發起邀約
// → 另一位球友 S-08 邀約列表 → S-09 邀約詳情 → 報名
test('球友預約並發起邀約，另一位球友從列表報名', async ({ page, browser }) => {
  const host = await registerPlayer(3, '發起人') // 中階
  const guest = await registerPlayer(2, '報名者') // 初階
  // 先用 API 找出一定還開放的時段，畫面上再照著點
  const slot = await findOpenSlot()
  const title = uniq('E2E 主流程 ')

  // S-01 → S-03：找到球場
  await loginUI(page, host.account, host.password)
  await expect(page).toHaveURL('/')
  await content(page).getByText(slot.venueName).click()

  // S-04：選日期與時段
  await expect(page).toHaveURL(`/venues/${slot.venueId}`)
  await content(page).locator('label.ant-radio-button-wrapper', { hasText: formatDay(slot.date) }).click()
  const court = content(page)
    .locator('strong', { hasText: new RegExp(`^場地 ${slot.court_no}$`) })
    .locator('xpath=ancestor::div[1]')
  await court.getByRole('button', { name: new RegExp(`^${slot.start_time}–${slot.end_time}`) }).click()

  // S-05：確認預約
  await expect(page).toHaveURL(`/reserve/${slot.id}`)
  await expect(content(page)).toContainText(slot.venueName)
  await expect(content(page)).toContainText(formatMoney(slot.price))
  await page.getByRole('button', { name: '確認預約' }).click()
  await expectToast(page, '預約成功')

  // S-06：我的預約 → 發起邀約
  await expect(page).toHaveURL('/me/reservations')
  await expect(content(page)).toContainText(`${slot.start_time}–${slot.end_time}`)
  await content(page).getByRole('button', { name: '發起邀約' }).click()

  // S-07：填寫邀約
  await expect(page).toHaveURL(/\/invitations\/new\?reservation_id=\d+$/)
  await expect(content(page)).toContainText('結算時間')
  await page.getByLabel('邀約名稱').fill(title)
  await page.getByLabel(/人數上限/).fill('4')
  for (const [label, option] of [
    ['分級下限', '初階'],
    ['分級上限', '高階'],
  ]) {
    await page.locator('.ant-form-item', { hasText: label }).locator('.ant-select-selector').click()
    await page.locator(`.ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option[title="${option}"]`).click()
  }
  await expect(content(page)).toContainText(`滿 4 人時：${formatMoney(Math.ceil(slot.price / 4))}`)
  await page.getByRole('button', { name: '發起邀約' }).click()
  await expectToast(page, '已發起邀約')

  // S-09（發起人）：只有自己一人
  await expect(page).toHaveURL(/\/invitations\/\d+$/)
  const invitationUrl = new URL(page.url()).pathname
  await expect(content(page)).toContainText(title)
  await expect(content(page)).toContainText('1/4 人')
  await expect(content(page)).toContainText(`每人 ${formatMoney(slot.price)}`)
  await expect(content(page).getByRole('button', { name: '取消邀約' })).toBeVisible()

  // S-08（另一位球友）：依日期篩選後找到這場邀約
  const guestPage = await pageAs(browser, guest.account, guest.password)
  await guestPage.goto('/invitations')
  await pickDate(guestPage, '全部日期', slot.date)
  const card = content(guestPage).locator('a', { hasText: title })
  await expect(card).toContainText('1/4 人')
  await card.click()

  // S-09（另一位球友）：報名後人數與每人金額更新
  await expect(guestPage).toHaveURL(invitationUrl)
  await guestPage.getByRole('button', { name: /報\s*名/ }).click()
  await expectToast(guestPage, '已報名')
  await expect(content(guestPage)).toContainText('2/4 人')
  await expect(content(guestPage)).toContainText(`每人 ${formatMoney(Math.ceil(slot.price / 2))}`)
  await expect(content(guestPage)).toContainText('你已報名這場邀約')

  // 發起人重新整理後看得到新的參加者
  await page.reload()
  await expect(content(page)).toContainText('2/4 人')
  await expect(content(page)).toContainText(guest.nickname)
})
