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

## 前端 mock 模式的測試帳號

`VITE_USE_MOCK=true` 時，前端不連後端，資料放在記憶體裡（報名、預約、取消會真的改變資料，重新整理頁面會重置）。
登入的帳號決定角色，密碼隨意：

| 帳號 | 角色 | 可以看的畫面 |
|---|---|---|
| 任意（例如 `ann`） | 球友 Ann | S-01 到 S-11 |
| `owner` | 球場方 | S-12 到 S-14 |
| `admin` | 管理員 | S-15 到 S-17 |

測試錯誤碼：密碼填 `wrong` 回 `INVALID_CREDENTIALS`；帳號 `pending` 回 `ACCOUNT_PENDING`；帳號 `banned` 回 `ACCOUNT_SUSPENDED`。
邀約也有現成案例：12 是我發起的、13 可以報名、14 已額滿、15 分級不符、16 已鎖定可測出席確認。

## 本機測試

```
cd backend && pip install -r requirements.txt && pytest
cd frontend && npm install && npm run lint && npm run typecheck
```
