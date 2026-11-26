# 揪拍 Shuttle Shuttle：壓力與併發測試報告

任務 8（成員 3）。驗證兩條非功能需求（docs/02 第 5 章）：

- **NFR-01**：一般 API 在本機環境 95% 的請求在 500 ms 內完成。
- **NFR-03**：同一時段同時預約只成功一筆；同一邀約單同時報名不超過人數上限。

腳本與執行步驟見 [backend/stress/README.md](../backend/stress/README.md)。

## 1. 結論

| 項目 | 改善前（11/25） | 改善後（11/26） | 結果 |
|---|---|---|---|
| 全部請求 p95 | 3600 ms | **81 ms** | 改善後通過 NFR-01 |
| `GET /invitations` p95 | 4900 ms | **160 ms** | 改善後通過 |
| 每秒處理請求數 | 19.8 | 26.9 | 相同人數下多處理 36% 的請求 |
| 失敗率 | 0% | 0% | 通過 |
| 資料一致性 8 項檢查 | 全部 0 | 全部 0 | 通過 NFR-03 |

改善前 `GET /invitations` 對每一張開放中的邀約單各查一次預約摘要（決議 21），300 張單一次請求要 600 個以上的查詢，
而且佔住唯一的 worker，讓其他端點的 p95 也被拖到 1 秒左右。依決議 21 的約定（超過 500 ms 再改批次版），
改成一次取回全部預約摘要（`reservations.get_reservation_summaries`，固定 2 個查詢）後，全部端點的 p95 都在 160 ms 以內。

## 2. 測試環境

| 項目 | 內容 |
|---|---|
| 機器 | Apple M3、8 核心、16 GB 記憶體（Docker 分配 8 核心、約 8 GB） |
| 後端 | docker compose 的開發設定：Python 3.12、FastAPI、uvicorn **單一 worker**（`--reload`），結算排程同時在跑 |
| 資料庫 | PostgreSQL 16（同一台機器的容器） |
| 壓測工具 | Locust 2.32.4（官方映像，接到 compose 的網路，直接打 `http://backend:8000`） |

壓測工具、後端與資料庫都在同一台筆電上，數字代表「本機環境」（NFR-01 的條件），不代表正式部署的效能。

## 3. 測試資料

由 `python -m stress.seed_stress` 建立，預約、邀約、報名都經過 service，業務規則與正式流程相同。

| 資料 | 數量 |
|---|---|
| 球友帳號 | 50 位（`stress_p001` 到 `stress_p050`，分級平均分在 1 到 5） |
| 球場方帳號 | 1 位（`stress_owner`） |
| 球場、場地 | 5 個球場，每個 4 個場地，共 20 個場地 |
| 時段 | 1960 個（明天起 14 天，每天 08:00 到 22:00 每 2 小時一段） |
| 開放中的邀約單 | 300 張（平均散在 14 天、4 個球場），已有 886 筆報名（不含發起人） |

300 張開放中的邀約單是刻意放大的數量，用來量出 `GET /invitations` 隨單數變多時的成本。
改善後那次執行時，有 19 張單已過結算時間被排程鎖定，開放中的單是 281 張；少了約 6%，不影響結論（第 6 節有沒有負載時的單次量測）。

## 4. 測試情境

50 位虛擬使用者（45 位球友、5 位球場方），每秒加入 5 位，全部上線後持續到 5 分鐘；每位使用者每 1 到 3 秒操作一次。
登入只在開始時做一次（argon2 雜湊本來就慢，不讓它佔掉大部分請求）。

| 角色 | 操作（括號內為權重） |
|---|---|
| 球友 | 搜尋球場（3）、帶座標搜尋（3）、球場詳情（2）、查某天時段（3）、邀約列表（4）、帶座標的邀約列表（2）、依日期與分級篩選邀約（1）、邀約詳情（3）、我的預約（1）、我的邀約（1）、我的資料（1）、信譽紀錄（1）、**預約後取消（1）**、**報名後退出（1）** |
| 球場方 | 我的球場（1）、自己球場的預約（3）、時段管理 `status=all`（2） |

- **預約後取消**：所有人都搶「壓測羽球館 1」4 到 6 天後的時段（每天 28 個），製造同一時段同時預約的競爭；取消在 24 小時前，不會被扣分。
- **報名後退出**：從邀約列表隨機挑一張報名，成功就馬上退出；會遇到額滿、分級不符等情況。
- 業務上預期的拒絕（`SLOT_TAKEN`、`SLOT_NOT_OPEN`、`INVITATION_FULL`、`ALREADY_JOINED`、`LEVEL_NOT_ALLOWED`、`INVITATION_CLOSED`）是正確的回應，算成功；其他非 2xx 都算失敗。

## 5. NFR-01：回應時間

兩次執行的條件完全相同（同一份資料、同樣的情境與人數），只差在 `GET /invitations` 與 `GET /me/invitations` 取預約摘要的方式。單位：ms。

| 端點 | 改善前 請求數 | 改善前 p50 | 改善前 p95 | 改善後 請求數 | 改善後 p50 | 改善後 p95 | 改善後 p99 |
|---|---|---|---|---|---|---|---|
| `GET /invitations` | 752 | 2900 | **4900** | 978 | 52 | **160** | 220 |
| `GET /invitations?lat&lng` | 326 | 2800 | **4600** | 476 | 52 | 120 | 170 |
| `GET /invitations?date&level_id` | 145 | 2800 | **4500** | 254 | 38 | 83 | 110 |
| `GET /invitations/{id}` | 506 | 91 | 1200 | 762 | 9 | 34 | 60 |
| `GET /me/invitations` | 170 | 540 | 1900 | 263 | 31 | 82 | 130 |
| `GET /me/reservations` | 163 | 74 | 1000 | 256 | 11 | 33 | 56 |
| `GET /me` | 184 | 28 | 1100 | 241 | 4 | 16 | 38 |
| `GET /me/credit` | 167 | 38 | 1200 | 250 | 5 | 17 | 50 |
| `GET /venues` | 595 | 38 | 1000 | 741 | 6 | 24 | 50 |
| `GET /venues?lat&lng` | 520 | 35 | 980 | 712 | 6 | 19 | 40 |
| `GET /venues/{id}` | 349 | 33 | 1100 | 505 | 5 | 15 | 38 |
| `GET /venues/{id}/slots` | 707 | 35 | 1100 | 941 | 6 | 19 | 34 |
| `GET /levels` | 45 | 9 | 96 | 45 | 9 | 40 | 61 |
| `POST /reservations` | 183 | 69 | 690 | 251 | 9 | 23 | 40 |
| `DELETE /reservations/{id}` | 182 | 70 | 700 | 251 | 7 | 20 | 32 |
| `POST /invitations/{id}/join` | 177 | 65 | 870 | 258 | 8 | 32 | 53 |
| `DELETE /invitations/{id}/join` | 61 | 31 | 480 | 108 | 5 | 15 | 23 |
| `GET /me/venues`（球場方） | 93 | 58 | 1200 | 125 | 7 | 21 | 48 |
| `GET /venue-owner/reservations`（球場方） | 342 | 150 | 1300 | 367 | 20 | 60 | 110 |
| `GET /venues/{id}/slots?status=all`（球場方） | 223 | 42 | 1200 | 230 | 6 | 17 | 31 |
| `POST /auth/login`（每人一次） | 50 | 120 | 450 | 50 | 170 | 300 | 310 |
| **全部** | **5940** | **89** | **3600** | **8064** | **10** | **81** | **160** |

- 兩次都沒有失敗的請求。
- 改善後最慢的單一請求是 588 ms（`GET /invitations?lat&lng`，壓測剛開始、使用者陸續登入的時候）；p99 都在 220 ms 以內。
- 登入是 argon2 雜湊，本來就比較慢，但 p95 仍在 500 ms 以內。

## 6. 瓶頸分析

**沒有負載時的單次請求**（同一份資料，連打 5 次取中間值）：

| 端點 | 改善前 | 改善後 |
|---|---|---|
| `GET /invitations` | 約 230 ms | 約 50 ms |
| `GET /me/invitations` | — | 約 25 ms |
| `GET /venues`（對照） | 約 5 ms | 約 7 ms |

**原因**：`GET /invitations` 先取出所有開放中且未過結算時間的邀約單，在程式裡篩選、排序、分頁。日期與球場在其他模組，所以每一張單都要向 reservations 取預約摘要。
改善前逐筆呼叫 `get_reservation_summary`，每次查預約與時段各一次；300 張單就是 600 個以上的查詢，單次就要 230 ms。
本機後端只有一個 worker，這支請求佔住時其他請求只能排隊，所以其他端點的 p50 仍然很快，p95 卻被拉到 1 秒左右。

**改善**（依決議 21：超過 500 ms 再做批次版）：

- reservations 新增 `get_reservation_summaries(db, reservation_ids)`：預約一次、時段資訊一次（`venues.get_slot_infos`），不論幾筆都是 2 個查詢，每筆格式與 `get_reservation_summary` 相同。
- invitations 的 `_reservation_summaries` 改呼叫批次版，`GET /invitations` 與 `GET /me/invitations` 都受益。
- 模組邊界不變：invitations 仍然只呼叫 reservations 的 service，不讀對方的資料表。
- 回應不變：測試用 11 種查詢條件（分頁、日期、分級、距離與組合）比對批次版與逐筆版，回應逐字相同；另外測試批次版固定 2 個查詢。

**還沒解決的部分**：`GET /invitations` 仍會讀出全部開放中的單再在程式裡分頁，成本隨開放中的單數線性成長，只是每張單的成本從約 2 個查詢降到幾乎為零。
以目前的規模（數百張）沒有問題；如果開放中的單到數千張，要考慮把日期與開打時間放進 invitations 表，或改成資料庫分頁。

## 7. NFR-03：資料一致性

每次壓測後執行 `python -m stress.check_integrity`，直接查表核對。兩次執行的結果都是 8 項全部為 0：

| 檢查項目 | 改善前 | 改善後 |
|---|---|---|
| 同一時段有兩筆以上未取消的預約 | 0 | 0 |
| 時段為 booked 卻沒有未取消的預約 | 0 | 0 |
| 有未取消的預約，時段卻不是 booked | 0 | 0 |
| 邀約單參加人數超過上限 | 0 | 0 |
| 開放中的邀約單沒有發起人的參加紀錄 | 0 | 0 |
| 同一人在同一張邀約單有兩筆參加紀錄 | 0 | 0 |
| 壓測帳號被扣分 | 0 | 0 |
| 壓測帳號信譽不是 100 | 0 | 0 |

兩次壓測合計：壓測帳號的預約 741 筆（含種子資料的 300 筆），其中「預約後取消」441 筆；報名後退出的參加紀錄都已刪除，參加紀錄維持 1186 筆（300 位發起人加 886 筆報名）。

壓測證明的是「長時間、多人同時操作下規則仍然成立」。「剛好同一瞬間」的競爭由 pytest 的併發測試負責（多執行緒用 barrier 同時送出），涵蓋：

| 規則 | 測試 |
|---|---|
| 同一時段只成功一筆 | `tests/reservations/test_reservations.py::test_concurrent_booking_only_one_succeeds`（8 人搶 1 個時段） |
| 報名不超過上限 | `tests/invitations/test_create_join.py::test_concurrent_join_last_seat`、`test_concurrent_join_many_seats`（10 人搶 5 個名額） |
| 報名與退出、取消、結算同時發生 | `tests/invitations/test_leave_cancel.py`、`tests/invitations/test_settle.py` 的 `test_concurrent_*` |
| 同一事件只扣一次分 | `tests/test_concurrency.py::test_concurrent_penalty_for_same_event_deducts_once`、`tests/reservations/test_reservations.py::test_concurrent_no_show_deducts_once` |
| 關閉場地時時段異動要等待 | `tests/test_concurrency.py::test_slot_changes_wait_for_court_being_closed` |

## 8. 限制

- 壓測工具、後端與資料庫在同一台機器，會互相搶 CPU；正式部署（多 worker、獨立資料庫）的數字會不同。
- 只跑 50 人、5 分鐘；沒有做找極限的測試（逐步加人直到失敗）。
- 壓測資料寫在開發資料庫，執行完要清掉請用 `docker compose down -v`。
- 原始輸出（CSV、HTML）在 `backend/stress/results/`，不提交；重跑步驟見 README。
