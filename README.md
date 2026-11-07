# 羽球零打預約平台

規格見 [docs/](docs/)，開發規則見 [CLAUDE.md](CLAUDE.md)。

## 啟動

```
docker compose up --build
```

- 前端：http://localhost:5173（預設 `VITE_USE_MOCK=true`，用 docs/04 範例當資料）
- 後端：http://localhost:8000，API 文件：http://localhost:8000/docs

骨架階段所有 API 回傳 docs/04 的假資料，尚未接資料庫。登入後帶任何 Bearer token 都視為假使用者，
可用 header `X-Mock-Role: player | venue_owner | admin` 切換角色。

## 本機測試

```
cd backend && pip install -r requirements.txt && pytest
cd frontend && npm install && npm run lint && npm run typecheck
```
