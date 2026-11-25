import { defineConfig } from '@playwright/test'

// E2E（npm run e2e）：接真後端跑主流程。先用 docker compose 啟動 postgres 與 backend（見 README「E2E 測試」）。
// Playwright 會另外用 VITE_USE_MOCK=false 啟動一個 Vite（預設 5174，不和 docker 的 5173 衝突）。
const API_URL = process.env.E2E_API_URL ?? 'http://localhost:8000'
const PORT = Number(process.env.E2E_PORT ?? 5174)

export default defineConfig({
  testDir: 'e2e',
  // 測試會改資料庫（預約、報名、核准），依序執行比較好追問題
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 8_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  globalSetup: './e2e/global-setup.ts',
  use: {
    baseURL: `http://localhost:${PORT}`,
    // 手機優先（docs/05）
    viewport: { width: 360, height: 800 },
    locale: 'zh-TW',
    timezoneId: 'Asia/Taipei',
    // 沒有下載 Playwright 的 Chromium 時，可以用 E2E_BROWSER_CHANNEL=msedge 或 chrome 改用本機瀏覽器
    channel: process.env.E2E_BROWSER_CHANNEL || undefined,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: `npx vite --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    env: { VITE_USE_MOCK: 'false', VITE_PROXY_TARGET: API_URL },
  },
})
