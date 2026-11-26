# 專案進度

截至 2026-11-07，main 在共用元件 PR（#6）合併之後。規格見 [docs/](docs/)，每個 PR 做完請順手更新這份。

狀態：⬜ 待做　🟨 進行中　✅ 完成

## 里程碑（docs/01 第八章）

| 狀態 | 里程碑 | 日期 |
|---|---|---|
| ✅ | 規則、DDL、API 清單凍結 v1 | 11/6 |
| ✅ | repo、骨架、CI 可用，全員能 docker compose up（PR #1 已合併，CI 通過） | 11/8 |
| ✅ | 球場方能上架時段，球友能搜尋並預約（後端全部真實作，畫面已接真後端點過） | 11/10 |
| ✅ | 主流程跑通：搜尋、預約、發起、報名（成員 2 已在真後端點過發起與報名） | 11/14 |
| ⬜ | 文件 A 到 D 定稿，完成一致性檢查 | 11/16 |
| ⬜ | 8 分鐘簡報與 demo 彩排，備好備用錄影 | 11/17 |
| ⬜ | 期中檢核報告 | 11/18 |

## 任務表（每人從上往下領）

### 怎麼領任務

1. 從最新的 main 開分支，名稱照下表（`git checkout main && git pull && git checkout -b <分支>`）。
2. 一個分支只做表上那一列，做完開 PR、填 PR 範本、更新本檔的狀態，再領下一列。
3. 「要等誰」那欄有編號的，要等對方的 PR 合併進 main 才能開始；沒寫的可以直接開工。
4. PR 要小：當天或隔天就送審，不要累積好幾個功能一起送。
5. 後端現在回傳假資料、前端有 mock，所以前端不必等後端；後端改完把 `VITE_USE_MOCK` 設為 false 即可切換。
6. 動到資料表或 API 規格的 PR，要成員 3 與一位前端核准；成員 3 自己的 PR 由成員 4 核准，再加一位前端。
7. 卡住或需要改別人負責的檔案（例如 `main.py`、`deps.py`），先在 Issue 或群組說一聲再動。
8. **後端的完成範圍是 docs/04 第 4 章自己那一節的全部端點**，不只是任務表的列。全部做完後，對照下方「後端端點對照」逐條確認，不能有端點還是假資料。
9. **前端接真後端（11/12 檢查點起）**：自己負責的畫面所對應的後端 PR 合併進 main 後，把 `VITE_USE_MOCK` 設為 false，實際點過一次主流程。真後端的行為和 mock 不同（篩選結果、排序、錯誤碼、欄位名稱）時，在 PR 或群組回報，由對應的後端成員修，不要在前端自己繞過；mock 的行為是依 docs/04 寫的參考。

順序是依 11/10（球場方上架、球友搜尋預約）、11/12（前後端接上）、11/14（主流程跑通）三個檢查點排的；有調整請直接改這張表。

### 成員 3（後端）

| 順序 | 分支 | 要做什麼 | 對應規格 | 完成條件 | 要等誰 |
|---|---|---|---|---|---|
| ✅ 已完成 | ~~`feat/db-migration`~~（#41） | 第一支 Alembic migration（9 張表、兩個部分唯一索引）與種子資料 | docs/03 第 2 章 | `alembic upgrade head` 可在 compose 的 postgres 成功；種子含五級分級、管理員、已審核球場方與示範球場時段、球友 | 無（最先做，其他後端都在等它） |
| ✅ 已完成 | ~~`feat/venues-search`~~（#43） | 球場、場地、時段的新增、修改、刪除與查詢：`GET /venues`（q、lat、lng、分頁，帶 lat、lng 依距離由近到遠）、`GET /venues/{id}`、`GET /venues/{id}/slots`（date、status：open 為預設，另有 booked、closed、all；all 只限該球場的球場方）、`GET /me/venues`、`POST·PUT /venues`、`POST /venues/{id}/courts`、`PUT /courts/{id}`、`POST /courts/{id}/slots`、`PUT·DELETE /slots/{id}` | UC-03、10、11；docs/04 4.2 | 有測試；球場方只能改自己的球場；已預約的時段不能修改、只能刪 open 的；`venues.service` 提供「取得球場座標」的方法給 invitations 呼叫（模組間不直接查表） | 1 |
| ✅ 已完成 | ~~`feat/reservations-book`~~（併入 #44） | 預約：交易內 `select for update` 鎖時段並記錄當下價格 | UC-04；BR-01、02、11 | 併發測試（兩人同時預約只成功一筆，後到者回 `SLOT_TAKEN`）；信譽不足回 `CREDIT_TOO_LOW` | 2 |
| ✅ 已完成 | ~~`feat/reservations-list`~~（併入 #44） | `GET /me/reservations`（分頁）、`GET /reservations/{id}` | UC-04、12；docs/04 4.3 | 球友只看得到自己的預約；詳情限預約者或該球場的球場方，否則回 `FORBIDDEN`；回應含 `invitation_id`（沒有則為 null）；S-06 靠這支，期中必做 | 3 |
| ✅ 已完成 | ~~`feat/reservations-cancel`~~（併入 #44） | 取消預約 `DELETE /reservations/{id}`；邀約單同步取消 | UC-05；BR-12 | 邀約單已鎖定時回 `RESERVATION_HAS_LOCKED_INVITATION`；時段回到 open | 3 |
| ✅ 已完成 | ~~`feat/penalties-apply`~~（#42） | 扣分：`insert ... on conflict do nothing`，只在真的插入時扣分 | BR-11；docs/03 第 4 章 | 同一事件重複呼叫只扣一次（測試）；另提供 `list_penalties(db, user_id)`（由舊到新，決議 23，`feat/penalties-list-order`）給成員 4 的 `GET /me/credit` 呼叫 | 1 |
| ✅ 已完成 | ~~`feat/reservations-owner`~~（併入 #44） | 球場方預約清單 `GET /venue-owner/reservations`（venue_id、date、status、分頁）、付款狀態 `PATCH /reservations/{id}/pay-status`、確認預約者到場 `PATCH /reservations/{id}/attendance`（未到則扣 host_no_show） | UC-08、12；docs/04 4.3 | 非該球場的球場方一律回 `FORBIDDEN`；重複確認不重複扣分 | 3、5 |
| ✅ 已完成 | ~~`feat/settle-scheduler`~~（#45；`feat/reservations-direct-invitations` 拿掉 getattr 退路） | APScheduler 每分鐘結算到期邀約單（期末） | UC-13；ADR-04 | 重複執行不出錯（接成員 4 #31 的 settle_due 測過） | 成員 4 的結算邏輯（#31 已合併） |
| 🟨 8 待審（PR #81） | `feat/test-concurrency` | 壓力與併發測試（期末，不可砍）：Locust 情境、壓測資料、壓測後資料一致性檢查（`backend/stress/`），報告 [docs/06-stress-test.md](docs/06-stress-test.md) | NFR-01、03 | 50 人 5 分鐘：全部請求 p95 3600 → 81 ms、`GET /invitations` p95 4900 → 160 ms，失敗 0；一致性檢查 8 項全為 0。`GET /invitations` 逐筆呼叫超過 500 ms，依決議 21 改呼叫批次版 `get_reservation_summaries`（成員 4 同意） | 3、成員 4 的報名 |

### 成員 4（後端）

| 順序 | 分支 | 要做什麼 | 對應規格 | 完成條件 | 要等誰 |
|---|---|---|---|---|---|
| ✅ 已合併（PR #12） | `docs/resolve-conflicts` | 解決 docs/01～05 與文件 A～D 在 auth、invitations 的 18 項衝突，改 docs/01～04（結算時間判斷、報名檢查順序、扣分存負數、penalties 加 reason、新錯誤碼 LEVEL_EXISTS／LEVEL_IN_USE 等），決議表見 PR 說明 | docs/01～04；BR-04～06、11～14 | 成員 3 與一位前端核准；之後 1、3、4、5、6、7、7b 照新寫法實作 | 無 |
| ✅ 1 已合併（PR #13） | `feat/auth-jwt` | JWT 與密碼雜湊，取代 `deps.py` 的假使用者；處理停權與待審核；登入 `POST /auth/login`（pending、suspended 不能登入） | NFR-02；BR-13、14；UC-01 | 沒帶 token 回 401；停權與 pending 帳號回對應錯誤碼（每次請求重讀使用者）；`X-Mock-Role` 移除。docs PR #12 已合併；成員 3 的 migration（PR #41）已合併，已用 migration 建表跑過全部測試，轉正式 PR | 成員 3 的 1（已合併） |
| ✅ 2 已合併（PR #21） | `feat/auth-register-login` | 註冊、個人資料與分級：`POST /auth/register`、`GET /levels`、`GET·PUT /me`（登入已移到 1） | UC-01、02；docs/04 5.1 | 球場方註冊為 pending；`GET·PUT /me` 有測試。PR base 是 `feat/auth-jwt`，1 合併後改成 main；請依序合併 #13 → #21 → #22 | 1 |
| ✅ 3 已合併（PR #29） | `feat/invitations-create-join` | 發起邀約 `POST /invitations`（自動建立發起人的參加紀錄）、報名 `POST /invitations/{id}/join` | UC-06、07；BR-03、04、05、07 | 每人金額進位有測試；分級不符、額滿、重複報名各回對應錯誤碼；併發報名不超過上限 | 2、成員 3 的 3（都已合併）。PR base 改成 main；請依序合併 #29 → #30 → #31 → #39 → #40 |
| ✅ 3b 已合併（PR #39） | `feat/invitations-list-detail` | `GET /invitations`（date、level_id、lat、lng、分頁；預設只回開放報名的；帶 lat、lng 依距離排序）、`GET /invitations/{id}`（含參加者與 `my_status`）、`GET /me/invitations`（我發起的與我參加的） | UC-07；docs/04 4.4、5.4、5.5 | 篩選、分頁、排序有測試；參加者只回暱稱與分級（NFR-06），查看者是發起人時另外附 `user_id`、`attend_status`、`pay_status`（PR #50，S-10 用）；`current_count`、`per_person_fee` 正確；距離排序透過 `venues.service` 取得座標，不直接查 venues 資料表；S-08、S-09 靠這支，期中必做 | 3、成員 3 的 2。PR base 是 `feat/invitations-settle`；座標依 ADR-09（docs PR #37）呼叫 `venues.get_venue_locations`（決議 20）；預約摘要逐筆呼叫 `get_reservation_summary`（決議 21）；期末壓測超過 500 ms，改呼叫批次版 `get_reservation_summaries`（任務 8） |
| ✅ 4 已合併（PR #30） | `feat/invitations-leave-cancel` | 退出 `DELETE /invitations/{id}/join`、取消邀約單 `POST /invitations/{id}/cancel` | UC-07；BR-06、08 | 發起人不能退出；鎖定後不能退出或取消 | 3。PR base 是 `feat/invitations-create-join`；請依序合併 #29 → #30 → #31 |
| ✅ 5 已合併（PR #31） | `feat/invitations-settle` | 結算邏輯與管理員手動觸發 `POST /admin/invitations/{id}/settle` | UC-13；BR-06 | 寫入鎖定人數；重複執行不出錯 | 3、4。PR base 是 `feat/invitations-leave-cancel`；成員 3 的 7（排程，已合併）呼叫 `settle_due(db, now)`；請依序合併 #29 → #30 → #31 |
| ✅ 6 已合併（PR #40） | `feat/invitations-attendance` | 發起人確認出席 `POST /invitations/{id}/attendance`、未到者扣分；更新參加者付款狀態 `PATCH /invitations/{id}/participants/{user_id}/pay-status`（期末） | UC-08；BR-09、11 | 重複送出不重複扣分；`marks` 必須涵蓋所有非發起人參加者 | 5、成員 3 的 5。PR base 是 `feat/invitations-list-detail`；成員 3 的 `apply_penalty` 合併後轉正式 PR |
| ✅ 7 已合併（PR #22） | `feat/auth-admin` | 管理員（期末）：`GET /admin/users`（role、status、q）、`PUT /admin/users/{id}/status`（審核、停權）、`POST /admin/users/{id}/credit-adjust`、`POST·PUT·DELETE /admin/levels` | UC-14 到 17 | 刪除使用中的分級回 409；所有端點只有 admin 能呼叫。PR base 是 `feat/auth-register-login`；credit-adjust 已改用成員 3 的 `penalties.adjust_credit`（#42 已合併）；請依序合併 #13 → #21 → #22 | 2、成員 3 的 5（已合併） |
| ✅ 7b 已合併（PR #38） | `feat/auth-credit` | `GET /me/credit`：目前分數與扣分紀錄（期末） | UC-09；docs/04 4.1 | 只回自己的紀錄；透過 `penalties.service.list_penalties` 取得，不直接查 penalties 資料表；由舊到新（決議 23） | 2、成員 3 的 5（都已合併；決議 23 由 #53 修正） |
| 8 | `feat/docs-test-plan` | 測試計畫（期末，不可砍） | 文件 E | — | 無 |

### 後端端點對照（docs/04 第 4 章，共 35 列）

後端全部做完後，逐條確認這些端點都不再是假資料。「分支」欄是負責的任務；同一列有多個方法的，每個都要做。

| 節 | 端點 | 負責 | 分支 |
|---|---|---|---|
| 4.1 | `POST /auth/login` | 成員 4 | `feat/auth-jwt` |
| 4.1 | `POST /auth/register` | 成員 4 | `feat/auth-register-login` |
| 4.1 | `GET /levels`、`GET /me`、`PUT /me` | 成員 4 | `feat/auth-register-login` |
| 4.1 | `GET /me/credit` | 成員 4 | `feat/auth-credit` |
| 4.1 | `GET /admin/users`、`PUT /admin/users/{id}/status`、`POST /admin/users/{id}/credit-adjust`、`POST·PUT·DELETE /admin/levels` | 成員 4 | `feat/auth-admin` |
| 4.2 | `GET /venues`、`GET /venues/{id}`、`GET /venues/{id}/slots`、`GET /me/venues` | 成員 3 | `feat/venues-search` |
| 4.2 | `POST·PUT /venues`、`POST /venues/{id}/courts`、`PUT /courts/{id}` | 成員 3 | `feat/venues-search` |
| 4.2 | `POST /courts/{id}/slots`、`PUT·DELETE /slots/{id}` | 成員 3 | `feat/venues-search` |
| 4.3 | `POST /reservations` | 成員 3 | `feat/reservations-book` |
| 4.3 | `GET /me/reservations`、`GET /reservations/{id}` | 成員 3 | `feat/reservations-list` |
| 4.3 | `DELETE /reservations/{id}` | 成員 3 | `feat/reservations-cancel` |
| 4.3 | `GET /venue-owner/reservations`、`PATCH /reservations/{id}/pay-status`、`PATCH /reservations/{id}/attendance` | 成員 3 | `feat/reservations-owner` |
| 4.4 | `POST /invitations`、`POST /invitations/{id}/join` | 成員 4 | `feat/invitations-create-join` |
| 4.4 | `GET /invitations`、`GET /invitations/{id}`、`GET /me/invitations` | 成員 4 | `feat/invitations-list-detail` |
| 4.4 | `DELETE /invitations/{id}/join`、`POST /invitations/{id}/cancel` | 成員 4 | `feat/invitations-leave-cancel` |
| 4.4 | `POST /invitations/{id}/attendance`、`PATCH /invitations/{id}/participants/{user_id}/pay-status` | 成員 4 | `feat/invitations-attendance` |
| 4.4 | `POST /admin/invitations/{id}/settle` | 成員 4 | `feat/invitations-settle` |
| 非端點 | 扣分 `apply_penalty`、`list_penalties` | 成員 3 | `feat/penalties-apply` |
| 非端點 | 每分鐘排程結算 | 成員 3 | `feat/settle-scheduler` |

### 成員 1（前端）

| 順序 | 分支 | 要做什麼 | 對應規格 | 完成條件 | 要等誰 |
|---|---|---|---|---|---|
| ✅ 已完成 | ~~`feat/docs-copilot-instructions`~~（PR #4） | 建立 `.github/copilot-instructions.md`，寫明費用公式、人數含發起人、模組邊界、欄位 snake_case | docs/01 第七章 | 組員用 Copilot 產生的程式碼會遵守這些規則 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s04-venue-detail`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-04 球場詳情與時段選擇 | S-04 | 日期選擇、場地與時段格、價格；載入中、空清單、錯誤碼；360 px 不跑版 | 無（先接 mock） |
| ✅ 已完成 | ~~`feat/frontend-s05-reserve`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-05 預約確認 | S-05；UC-04 | `SLOT_TAKEN` 顯示「這個時段剛被預約了，請重新選擇」並可返回重選 | 2 |
| ✅ 已完成 | ~~`feat/frontend-s06-my-reservations`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-06 我的預約：取消、發起邀約入口，並顯示我發起與我參加的邀約（`GET /me/invitations`） | S-06；UC-05；docs/04 4.4 | 取消後清單更新；已發起邀約的預約不再顯示發起入口；我的邀約可點進 S-09；錯誤碼有提示 | 3 |
| ✅ 已完成 | ~~`feat/frontend-s02-profile`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-02 個人資料與分級自評（附各級說明） | S-02；UC-02 | 顯示分級說明；儲存後有提示 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s12-venue-manage`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-12 球場與場地管理 | S-12；UC-10 | 球場表單、場地清單 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s01-register`~~（11/23 已用真後端驗證 API；11/24 已接真後端點過，手機寬度畫面確認） | S-01 補註冊與角色選擇 | S-01；UC-01 | 球場方註冊後提示「待審核」 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s03-gps`~~（11/23 已用真後端驗證 API 與距離排序；11/24 已接真後端點過，含定位允許與拒絕、手機寬度畫面確認） | S-03 補 GPS 距離排序 | S-03；UC-03 | 不授權定位時退回關鍵字搜尋 | 無 |
| ✅ 已完成 | ~~`feat/frontend-openapi-types`~~ | 用後端 OpenAPI 產生型別，取代手寫的 `api/types.ts` | docs/01 第七章 | `npm run typecheck` 通過 | 後端 API 穩定後 |

### 成員 2（前端）

| 順序 | 分支 | 要做什麼 | 對應規格 | 完成條件 | 要等誰 |
|---|---|---|---|---|---|
| ✅ 已完成 | ~~`feat/frontend-s08-invitation-list`~~（11/8；分頁 11/23 補上；11/23 已接真後端點過） | S-08 邀約列表：篩選與邀約卡片（人數 n/上限、每人金額） | S-08；UC-07 | 空清單有畫面；卡片欄位與 docs/04 5.4 一致 | 無（先接 mock） |
| ✅ 已完成 | ~~`feat/frontend-s09-invitation-detail`~~（11/22；11/23 已接真後端點過） | S-09 邀約詳情與報名、退出、取消 | S-09；UC-07 | 六個錯誤碼都有提示；只顯示暱稱與分級（NFR-06）；報名後人數與每人金額更新 | 1 |
| ✅ 已完成 | ~~`feat/frontend-s07-invitation-new`~~（11/22；11/23 已接真後端點過） | S-07 發起邀約：名稱、人數上限、分級範圍、結算時間、預估每人金額 | S-07；UC-06 | 人數限制 2 到 20；顯示結算時間；從 S-06 進來時網址帶 `?reservation_id=<預約 id>`，用它呼叫 `getReservation` 取得時段與費用，缺少時提示並回 S-06 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s13-slot-manage`~~（11/22；11/23 已接真後端點過，並用真的球場方帳號重測） | S-13 時段與價格管理 | S-13；UC-11 | 已預約的時段不可修改；可新增與調價、開放與關閉；用 `GET /venues/{id}/slots?status=all` 列出全部時段 | `docs/venues-slots-status`（docs/04 補 status 參數） |
| ✅ 已完成 | ~~`feat/frontend-s14-owner-reservations`~~（11/22；11/23 已接真後端點過，並用真的球場方帳號重測） | S-14 球場方預約清單（期中只看） | S-14；UC-12 | 清單可依球場、日期、狀態篩選 | 無 |
| ✅ 已完成 | ~~`feat/frontend-s14-owner-actions`~~（11/22，併入 `feat/frontend-s14-owner-reservations`） | S-14 期末處理：確認預約者到場或未到（`PATCH /reservations/{id}/attendance`）、更新付款狀態（`PATCH /reservations/{id}/pay-status`） | S-14；UC-08、12 | 未到要先確認再送出（用 `ConfirmButton`）；操作後清單更新；錯誤碼有提示 | 5 |
| ✅ 已完成 | ~~`feat/frontend-s11-credit`~~（11/23，從 6 拆出，先接 mock；11/25 已接真後端點過） | S-11 信譽紀錄 `GET /me/credit`（期末），S-02 的信譽分數旁加「查看紀錄」入口 | S-11；UC-09 | 顯示目前分數與扣分紀錄；低於 60 分有提示 | 無（先接 mock） |
| ✅ 已完成 | ~~`feat/frontend-s10-s11`~~（11/23，先接 mock；11/23 已接真後端點過） | S-10 出席確認與參加者付款狀態（`PATCH /invitations/{id}/participants/{user_id}/pay-status`）（期末；S-11 已拆到 `feat/frontend-s11-credit`）；S-09 的發起人在鎖定後有「確認出席與付款」入口 | S-10；UC-08 | 每位參加者都要標記才能送出；重複送出顯示 `ALREADY_CONFIRMED` 的提示 | `docs/invitations-participants-host`（參加者的 user_id 等欄位）；接真後端要等成員 4 的 3b、6 |
| ✅ 已完成 | ~~`feat/frontend-s15-s17-admin`~~（11/23；11/23 已接真後端點過） | S-15 到 S-17 管理員三個畫面（期末） | S-15 到 17；UC-14 到 17 | 審核、停權、調整信譽、分級維護 | 成員 4 的 7 |
| ✅ 已完成 | ~~`feat/test-e2e`~~（11/25；E2E 只在本機跑，CI 跑單元測試） | E2E 與前端單元測試（期末） | docs/01 第二章 | 主流程自動化通過 | 前面畫面完成 |

## 基礎建設

| 狀態 | 項目 | 負責 |
|---|---|---|
| ✅ | 後端骨架：五個模組、統一錯誤格式、假資料 API（43 個測試） | 成員 3 |
| ✅ | 前端骨架：路由、版面、登入狀態、API 封裝與 mock | 成員 1 |
| ✅ | docker-compose、PR 範本、CI 設定 | 成員 1、3 |
| ✅ | 技術選型確認 | 全員 |
| ✅ | main 分支保護（Rulesets：需 PR、1 人核准、CI 通過；管理者可繞過） | 成員 1 |
| ✅ | `.github/copilot-instructions.md`（給 Copilot 的規則） | 成員 1 |
| ✅ | 前端共用元件與 UI 約定（Money、SlotTime、PageTitle、ReservationCard、InvitationCard、ConfirmButton；見 docs/05-ui-guide.md） | 成員 1 |
| ✅ | Alembic 第一支 migration、種子資料（#41） | 成員 3 |
| ✅ | JWT 與密碼雜湊（取代 `deps.py` 的假使用者；PR #13 已合併） | 成員 4 |

## 後端模組（假資料 → 真邏輯）

| 狀態 | 模組 | 負責 | 目前 |
|---|---|---|---|
| ✅ | auth：註冊登入、個人資料、分級、管理員端點、信譽紀錄（#13、#21、#22、#38） | 成員 4 | 真實作 |
| ✅ | venues：球場、場地、時段、搜尋與 GPS 排序（#43） | 成員 3 | 真實作 |
| ✅ | reservations：預約、取消、付款狀態、到場確認（#44） | 成員 3 | 真實作 |
| ✅ | invitations：發起、報名、退出、取消、結算、出席確認（#29、#30、#31、#39、#40） | 成員 4 | 真實作 |
| ✅ | penalties：扣分與信譽門檻（#42） | 成員 3 | 真實作 |
| ✅ | 結算排程（期末） | 成員 3 | 真實作（#45 排程 + 成員 4 #31 的 settle_due） |

## 前端畫面（docs/02 第 3 章）

| 狀態 | 畫面 | 負責 |
|---|---|---|
| ✅ | S-01 登入與註冊 | 成員 1 |
| ✅ | S-02 個人資料與分級 | 成員 1 |
| ✅ | S-03 首頁：附近球場（含 GPS 排序） | 成員 1 |
| ✅ | S-04 球場詳情與時段選擇 | 成員 1 |
| ✅ | S-05 預約確認 | 成員 1 |
| ✅ | S-06 我的預約 | 成員 1 |
| ✅ | S-07 發起邀約 | 成員 2 |
| ✅ | S-08 邀約列表 | 成員 2 |
| ✅ | S-09 邀約詳情 | 成員 2 |
| ✅ | S-10 出席確認（期末） | 成員 2 |
| ✅ | S-11 信譽紀錄（期末） | 成員 2 |
| ✅ | S-12 球場與場地管理 | 成員 1 |
| ✅ | S-13 時段與價格管理 | 成員 2 |
| ✅ | S-14 球場方預約清單 | 成員 2 |
| ✅ | S-15 球場方審核（期末） | 成員 2 |
| ✅ | S-16 使用者與信譽管理（期末） | 成員 2 |
| ✅ | S-17 分級定義（期末） | 成員 2 |

## 文件與測試

| 狀態 | 項目 |
|---|---|
| ✅ | 文件 A 到 D 初稿（11/8 到 11/13） |
| 🟨 | 測試計畫、測試報告、壓力與併發測試（期末，不可砍）：壓力與併發測試報告 docs/06 待審（PR #81），測試計畫（文件 E）未完成 |
| ✅ | 後端整合測試 `backend/tests/test_integration.py`：預約→發起→報名→結算→出席→信譽→管理員調整的完整流程，與取消預約連動已鎖定、已完成的邀約單（成員 4，`test/integration`，已合併 #60） |
| 🟨 | 文件 G（AI 使用記錄）：從現在每天記錄 |

## 待確認

- 成員 1 到 4 的實際姓名。
- 期中報告日期：11/18（第 11 週）或第 12 週，請向助教確認。