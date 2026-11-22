import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 開發時把 /api 轉給後端；docker compose 內用 VITE_PROXY_TARGET=http://backend:8000
const target = process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Windows 資料夾掛進 Docker 容器時，Vite 收不到檔案變更通知，畫面會停在舊版；改用輪詢偵測
    watch: { usePolling: true },
    proxy: { '/api': { target, changeOrigin: true } },
  },
})
