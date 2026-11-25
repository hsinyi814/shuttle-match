# Copilot 指示：揪拍 Shuttle Shuttle

這是 monorepo：`backend`（FastAPI、SQLAlchemy、Alembic、PostgreSQL）、`frontend`（React、Vite、TypeScript、Ant Design）、`docs`。
規格都在 `docs/`：01 總計畫、02 需求規格與畫面清單、03 資料庫與規則、04 API 規格。
**不要自己發明欄位、端點或規則**，不確定時以 docs 為準；與 docs 衝突時，先改 docs（開 PR）再改程式。

## 業務規則（細節見 docs/02、03）

- 每人應付 = `ceil(場地總費用 ÷ 人數)`，無條件進位；人數**含發起人**；人數上限 2 到 20，也含發起人。不要用浮點數除法後四捨五入。
- 結算時間為開打前 2 小時；結算後邀約單鎖定，不可報名、退出或取消。結算前用目前人數，結算後用 `locked_headcount`。
- 同一時段只能有一筆有效預約：在交易內 `select ... for update` 鎖住時段並檢查狀態，資料庫另有部分唯一索引作最後防線。
- 預約時把時段當下價格記入 `reservations.total_fee`，之後調價不影響既有預約。
- 信譽初始 100，低於 60 不可預約與報名；同一事件同一人只扣一次分，靠資料庫唯一約束，不靠程式判斷。
- 只有預約者能對自己的有效預約發起邀約，一筆預約最多一張；發起人不能退出，只能取消邀約單。
- 時間一律 Asia/Taipei（ISO 8601 帶 +08:00）；金額為整數元；使用者表叫 `users`（`user` 是 PostgreSQL 保留字）。
- 可調參數（結算時數、信譽門檻、扣分、取消期限）放 `backend/app/config.py`，不要寫死在程式裡。

## 後端（`backend/app/`）

- 模組：`auth`、`venues`、`reservations`、`invitations`、`penalties`。每個模組有 `router.py`、`service.py`、`models.py`、`schemas.py`，測試放 `backend/tests/<模組>/`。
- **模組之間只呼叫對方的 `service`，不直接 import 或查詢對方的資料表。**
- 業務規則與資料庫交易放 `service.py`；`router.py` 只處理 HTTP、參數驗證與權限檢查，不寫規則。
- 錯誤一律 `raise AppError("錯誤碼")`（見 `app/errors.py`），回應格式為 `{code, message, details}`；錯誤碼定義在 docs/04 第 2 章，不要自己新增。
- 每支 API 都要檢查角色與資料擁有者（`app/deps.py` 的 `require_roles`），不能只靠前端擋。
- API 路徑前綴 `/api/v1`，欄位與回應格式以 docs/04 為準，欄位名稱用 snake_case。
- **改資料表一定要寫 Alembic migration**，並請成員 3 與一位前端核准。
- 新增或修改行為時，同步寫 pytest；重要規則（金額進位、重複報名、重複扣分、併發預約）要有測試。
- 其他參加者只看得到暱稱與分級，不可回傳帳號或聯絡方式。

## 前端（`frontend/src/`）

- React + Vite + TypeScript + Ant Design，全部畫面用 Ant Design 預設樣式，不另外寫樣式；手機優先，360 px 寬度要能用。
- **欄位名稱必須與 API 一致（snake_case）**，型別放 `src/api/types.ts`，不要在畫面裡改名成 camelCase。
- API 呼叫都走 `src/api/` 的封裝，不在畫面裡直接 `fetch`；token 由 `client.ts` 統一帶。
- 後端完成前用 `src/api/mock/` 的 mock（取自 docs/04 範例）；`VITE_USE_MOCK=false` 切換成真 API。
- 每張畫面都要處理載入中、空清單與錯誤三種狀態，可用 `components/PageState.tsx`；錯誤碼用 `errorMessage()` 轉成使用者看得懂的提示（對照見 docs/02 第 3 章與 `src/api/errors.ts`），不要直接顯示英文錯誤碼。
- **金額、日期、時段一律使用共用元件**（`Money`、`SlotTime`、`PageTitle`、`ReservationCard`、`InvitationCard`、`ConfirmButton`）與 `src/utils/format.ts`，不要自己格式化；用法與按鈕、提示訊息規則見 `docs/05-ui-guide.md`。
- 畫面編號對應 docs/02 第 3 章（S-01 到 S-17）；路由在 `src/router.tsx`，依角色用 `RequireAuth` 守門。

## 審核 Copilot 產出時特別看

1. 欄位名稱是不是自己編的、有沒有和 docs/04 對上。
2. 有沒有處理錯誤碼與載入中、空清單狀態。
3. 手機版面有沒有跑版。
4. 有沒有違反上面的模組邊界、金額進位、交易與鎖定規則。

## 其他

- 不直接 push main；分支命名 `feat/<模組>-<簡述>`，開 PR 並填 PR 範本。
- 不提交 `.env`，只放 `.env.example`；不提交密鑰或個資。
- 每個 PR 順手更新根目錄的 `PROGRESS.md`。
