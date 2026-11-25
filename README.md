# 揪拍 Shuttle Shuttle

羽球零打預約平台：找球場、揪球友、一起打球。（程式碼與 GitHub repo 沿用代號 `badminton-matching`。）

規格見 [docs/](docs/)，開發規則見 [CLAUDE.md](CLAUDE.md)。

## 啟動

```
docker compose up --build
```

- 前端：http://localhost:5173（預設 `VITE_USE_MOCK=true`，用 docs/04 範例當資料）
- 後端：http://localhost:8000，API 文件：http://localhost:8000/docs

骨架階段所有 API 回傳 docs/04 的假資料，尚未接資料庫。登入後帶任何 Bearer token 都視為假使用者，
可用 header `X-Mock-Role: player | venue_owner | admin` 切換角色。

## 真後端的種子帳號

`docker compose up` 啟動後端時會自動建立種子資料（資料庫第一次是空的才寫入；想重來用 `docker compose down -v`）。
前端要連真後端時，把 `docker-compose.yml` 的 `VITE_USE_MOCK` 改成 `"false"`（只在自己電腦，不要提交）。

| 帳號 | 密碼 | 暱稱 | 角色 | 用途 |
|---|---|---|---|---|
| `admin` | `Admin2026` | 揪拍管理員 | 管理員 | 審核球場方、使用者與信譽、分級 |
| `owner1` | `Owner2026` | 林老闆 | 球場方 | 管理三間球場、時段、預約清單 |
| `owner2` | `Owner2026` | 新球場老闆 | 球場方（待審核） | 登入會回 `ACCOUNT_PENDING`，用 admin 核准後才能登入 |
| `ann` | `Shuttle2026` | 小安 | 球友，中階 | 主要操作者，已發起「晚間零打」 |
| `bob` | `Shuttle2026` | 阿博 | 球友，初階 | 報名邀約的另一位球友，已發起「早場輕鬆打」 |
| `cat` | `Shuttle2026` | 凱特 | 球友，高階 | 已發起「高手對打」；測分級不符 |
| `dan` | `Shuttle2026` | 丹尼 | 球友，新手 | 已報名兩場邀約；測分級不符 |
| `eve` | `Shuttle2026` | 小夏 | 球友，初階，信譽 50 | 低於 60 分，預約與報名會回 `CREDIT_TOO_LOW` |

球場有飛羽運動館、拍拍羽球場、高手羽球館（都是虛構的展示資料，各 2 個場地），時段從明天起 14 天、每天 10:00、14:00、19:00 三段。
示範邀約的日期從「今天」往後推（明天、後天、三天後），每次重建資料庫都會重新排。

## 前端 mock 模式的測試帳號

`VITE_USE_MOCK=true` 時，前端不連後端，資料放在記憶體裡（報名、預約、取消會真的改變資料，重新整理頁面會重置）。
內容跟後端種子資料一樣：同樣的暱稱、三間球場（飛羽運動館、拍拍羽球場、高手羽球館）、三場示範邀約。
登入的帳號決定角色，密碼隨意：

| 帳號 | 角色 | 可以看的畫面 |
|---|---|---|
| 任意（例如 `ann`） | 球友 小安 | S-01 到 S-11 |
| `owner1`（或 `owner`） | 球場方 林老闆 | S-12 到 S-14 |
| `admin` | 管理員 揪拍管理員 | S-15 到 S-17 |

mock 只有一個「我」：不管用哪個球友帳號登入，操作的都是小安。

測試錯誤碼：密碼填 `wrong` 回 `INVALID_CREDENTIALS`；帳號 `owner2`（或 `pending`）回 `ACCOUNT_PENDING`；帳號 `banned` 回 `ACCOUNT_SUSPENDED`。
邀約的現成案例：12 晚間零打（我發起）、13 早場輕鬆打（可以報名）、14 高手對打（分級不符）；15 已額滿、16 已結算（可測出席確認）只有 mock 有。另外有一筆還沒發起邀約的預約（可測 S-07）和一個已關閉的時段（可測 S-13 重新開放）。

## 本機測試

```
cd backend && pip install -r requirements.txt && pytest
cd frontend && npm install && npm run lint && npm run typecheck && npm test
```

`npm test` 是前端單元測試（Vitest，`src/**/*.test.ts`），不需要後端，CI 也會跑。

## E2E 測試

E2E（Playwright，`frontend/e2e/`）接真後端跑主流程、S-09 的錯誤提示，以及球場方與管理員的操作。只在本機跑，CI 不跑。

```
docker compose up -d postgres backend
cd frontend
npx playwright install chromium   # 第一次才需要；不想下載可以改用本機瀏覽器，見下方
npm run e2e
```

- Playwright 會自己用 `VITE_USE_MOCK=false` 在 5174 port 啟動前端，不必先開 `npm run dev`。
- 球友帳號都在測試裡新註冊，可以重複執行；球場方與管理員用種子帳號 `owner1`、`admin`。
- 用本機的 Edge 或 Chrome：`E2E_BROWSER_CHANNEL=msedge npm run e2e`（Windows PowerShell 先 `$env:E2E_BROWSER_CHANNEL="msedge"`）。
- 後端不在 8000 port 時設 `E2E_API_URL`，例如 `E2E_API_URL=http://localhost:9000`。
- 失敗時會留下截圖與 trace：`npx playwright show-report`。
- 測試會在資料庫留下預約與邀約。時段不夠用時，用 `docker compose down -v` 重建資料庫（會清掉所有本機資料）。

## API 型別（由後端的 OpenAPI 產生）

前端的資料型別（`frontend/src/api/schema.d.ts`）是從後端的 OpenAPI 自動產生的，不要手動編輯。`frontend/src/api/types.ts` 負責取好記的名字，畫面一律從 `types.ts` import。

後端改了 API（欄位、錯誤碼的資料結構）之後，要更新：

```
# 1. 重新匯出後端的 OpenAPI 快照（不需要資料庫）
docker compose run --rm --no-deps backend python -c "import json; from app.main import app; print(json.dumps(app.openapi(), ensure_ascii=False, indent=2))" > frontend/openapi.json
# 2. 重新產生型別
cd frontend && npm run gen:api
# 3. 修掉 typecheck 報的錯（那就是前後端對不上的地方）
npm run typecheck
```

`openapi.json` 與 `schema.d.ts` 都要一起提交。
