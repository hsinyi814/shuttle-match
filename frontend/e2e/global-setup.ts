import { API, SEED, apiLogin } from './helpers'

// 跑測試前確認後端已啟動、種子帳號可以登入，失敗時直接說明原因，不要等到每支測試逾時
export default async function globalSetup() {
  try {
    await fetch(`${API}/levels`)
  } catch {
    throw new Error(`連不到後端 ${API}，請先執行 docker compose up -d postgres backend`)
  }
  try {
    await apiLogin(SEED.admin.account, SEED.admin.password)
    await apiLogin(SEED.owner.account, SEED.owner.password)
  } catch (e) {
    throw new Error(`種子帳號 admin、owner1 無法登入，請確認後端已執行 python -m app.seed：${(e as Error).message}`)
  }
}
