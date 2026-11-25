import { expect, test, type Page } from '@playwright/test'
import { api, content, createInvitation, expectToast, getAdminToken, pageAs, registerPlayer } from './helpers'

// S-09 的錯誤碼提示（docs/02 第 3 章）。畫面先停在「可以報名」的狀態，再用 API 改變狀態，模擬兩個人同時操作。
const clickJoin = (page: Page) => page.getByRole('button', { name: /報\s*名/ }).click()

test.describe('S-09 報名的錯誤提示', () => {
  test('人數已滿（INVITATION_FULL）', async ({ browser }) => {
    const host = await registerPlayer(3, '發起人')
    const first = await registerPlayer(3, '先報名')
    const late = await registerPlayer(3, '晚一步')
    const { invitationId } = await createInvitation(host, { maxPlayers: 2, minLevelSort: 1, maxLevelSort: 5 })

    const page = await pageAs(browser, late.account, late.password)
    await page.goto(`/invitations/${invitationId}`)
    await expect(content(page)).toContainText('1/2 人')
    await api(first.token, 'POST', `/invitations/${invitationId}/join`)

    await clickJoin(page)
    await expectToast(page, '人數已滿')
    // 重新載入後按鈕改成停用的「人數已滿」
    await expect(content(page)).toContainText('2/2 人')
    await expect(page.getByRole('button', { name: '人數已滿' })).toBeDisabled()
  })

  test('已經報名（ALREADY_JOINED）', async ({ browser }) => {
    const host = await registerPlayer(3, '發起人')
    const guest = await registerPlayer(3, '報名者')
    const { invitationId } = await createInvitation(host, { maxPlayers: 4, minLevelSort: 1, maxLevelSort: 5 })

    const page = await pageAs(browser, guest.account, guest.password)
    await page.goto(`/invitations/${invitationId}`)
    await expect(content(page)).toContainText('1/4 人')
    await api(guest.token, 'POST', `/invitations/${invitationId}/join`) // 另一個分頁已經報名

    await clickJoin(page)
    await expectToast(page, '你已經報名了')
    await expect(content(page)).toContainText('你已報名這場邀約')
  })

  test('邀約已取消（INVITATION_CLOSED）', async ({ browser }) => {
    const host = await registerPlayer(3, '發起人')
    const guest = await registerPlayer(3, '報名者')
    const { invitationId } = await createInvitation(host, { maxPlayers: 4, minLevelSort: 1, maxLevelSort: 5 })

    const page = await pageAs(browser, guest.account, guest.password)
    await page.goto(`/invitations/${invitationId}`)
    await expect(content(page)).toContainText('1/4 人')
    await api(host.token, 'POST', `/invitations/${invitationId}/cancel`)

    await clickJoin(page)
    await expectToast(page, '這場邀約已不開放報名')
    await expect(content(page)).toContainText('這場邀約已取消')
  })

  test('分級不符（LEVEL_NOT_ALLOWED）與信譽過低（CREDIT_TOO_LOW）', async ({ browser }) => {
    const host = await registerPlayer(3, '發起人')
    const beginner = await registerPlayer(1, '新手') // 低於分級下限（初階）
    const lowCredit = await registerPlayer(3, '低信譽')
    await api(await getAdminToken(), 'POST', `/admin/users/${lowCredit.id}/credit-adjust`, { delta: -50, reason: 'E2E 測試信譽過低' })
    const { invitationId } = await createInvitation(host, { maxPlayers: 4, minLevelSort: 2, maxLevelSort: 5 })

    const beginnerPage = await pageAs(browser, beginner.account, beginner.password)
    await beginnerPage.goto(`/invitations/${invitationId}`)
    await clickJoin(beginnerPage)
    await expectToast(beginnerPage, '你的分級不在這場邀約接受的範圍內')

    const lowCreditPage = await pageAs(browser, lowCredit.account, lowCredit.password)
    await lowCreditPage.goto(`/invitations/${invitationId}`)
    await clickJoin(lowCreditPage)
    await expectToast(lowCreditPage, '信譽分數過低，暫時不能預約或報名')
    await expect(content(lowCreditPage)).toContainText('1/4 人')
  })

  test('非發起人只看得到參加者的暱稱與分級（NFR-06）', async ({ browser }) => {
    const host = await registerPlayer(3, '發起人')
    const guest = await registerPlayer(2, '報名者')
    const viewer = await registerPlayer(2, '旁觀者')
    const { invitationId } = await createInvitation(host, { maxPlayers: 4, minLevelSort: 1, maxLevelSort: 5 })
    await api(guest.token, 'POST', `/invitations/${invitationId}/join`)

    const page = await pageAs(browser, viewer.account, viewer.password)
    await page.goto(`/invitations/${invitationId}`)
    await expect(content(page)).toContainText(host.nickname)
    await expect(content(page)).toContainText(guest.nickname)
    await expect(content(page)).toContainText('初階')
    // 帳號不會出現在畫面上
    await expect(content(page)).not.toContainText(host.account)
    await expect(content(page)).not.toContainText(guest.account)
  })
})
