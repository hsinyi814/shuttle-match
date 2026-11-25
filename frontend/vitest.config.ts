import { defineConfig } from 'vitest/config'

// 前端單元測試（npm test）：只測 src 裡不需要瀏覽器與後端的函式；E2E 在 e2e/，用 Playwright 跑（npm run e2e）
export default defineConfig({
  test: {
    include: ['src/**/*.test.ts'],
    environment: 'node',
  },
})
