# 羽球零打預約平台：API 規格書

2026-11-06。前後端的唯一契約。兩位後端依它實作，兩位前端依它和 [02 需求規格與畫面清單](02-requirements.md) 的畫面清單開發，後端寫好後前端再從 mock 切換成真的 API。11/6 凍結端點清單與回應格式；凍結後要改請開 PR，後端寫好後以 FastAPI 自動產生的 /docs 為最終依據，兩者有落差要立即修正。

## 1. 通則

- 路徑前綴 `/api/v1`；請求與回應都是 UTF-8 JSON，欄位名稱用 snake_case。
- 認證：`Authorization: Bearer` 加上 JWT；未登入回 401。
- 角色：player（球友）、venue_owner（球場方）、admin（管理員）。
- 時間戳用 ISO 8601 帶時區，例如 `2026-11-20T19:00:00+08:00`；日期用 `YYYY-MM-DD`；時間用 `HH:MM`。
- 金額是整數，單位元。
- 分頁查詢參數 page（預設 1）與 page_size（預設 20），回應為 items、page、page_size、total。
- 狀態碼：200 成功、201 建立、204 無內容、401 未登入、403 沒有權限、404 找不到、409 狀態衝突、422 輸入不符。

錯誤回應統一為：

```json
{ "code": "SLOT_TAKEN", "message": "這個時段已經被預約", "details": {} }
```

## 2. 錯誤碼

| 錯誤碼 | HTTP | 說明 |
|---|---|---|
| AUTH_REQUIRED | 401 | 未登入或 token 無效 |
| INVALID_CREDENTIALS | 401 | 帳號或密碼錯誤 |
| ACCOUNT_EXISTS | 409 | 帳號已被註冊 |
| ACCOUNT_PENDING | 403 | 球場方帳號尚未通過審核 |
| ACCOUNT_SUSPENDED | 403 | 帳號已被停權 |
| FORBIDDEN | 403 | 角色或資料擁有者不符 |
| CREDIT_TOO_LOW | 403 | 信譽分數低於門檻，不可預約或報名 |
| NOT_FOUND | 404 | 資源不存在 |
| VALIDATION_ERROR | 422 | 輸入格式或值不符，details 列出欄位 |
| SLOT_TAKEN | 409 | 時段已被預約 |
| SLOT_NOT_OPEN | 409 | 時段未開放或已關閉 |
| RESERVATION_NOT_ACTIVE | 409 | 預約不是有效狀態 |
| RESERVATION_HAS_LOCKED_INVITATION | 409 | 邀約單已鎖定，不可取消預約 |
| INVITATION_EXISTS | 409 | 該預約已發起過邀約單 |
| INVITATION_TOO_LATE | 409 | 已過結算時間，不可發起 |
| INVITATION_CLOSED | 409 | 邀約單不是開放報名狀態 |
| INVITATION_FULL | 409 | 人數已額滿 |
| ALREADY_JOINED | 409 | 已經報名 |
| LEVEL_NOT_ALLOWED | 403 | 分級不在邀約單接受的範圍 |
| HOST_CANNOT_LEAVE | 409 | 發起人不能退出，只能取消邀約單 |
| INVITATION_LOCKED | 409 | 邀約單已鎖定，不可退出或取消 |
| ATTENDANCE_NOT_ALLOWED_YET | 409 | 尚未到可確認出席的時間或狀態不符 |
| ALREADY_CONFIRMED | 409 | 出席已經確認過 |

## 3. 列舉值

| 欄位 | 可用值 |
|---|---|
| role | player、venue_owner、admin |
| user.status | active、pending、suspended |
| slot.status | open、booked、closed |
| reservation.status | active、cancelled、completed、no_show |
| pay_status | unpaid、paid |
| invitation.status | open、locked、completed、cancelled |
| attend_status | registered、attended、no_show |
| penalty.type | participant_no_show、host_no_show、late_cancel、admin_adjust |

## 4. 端點總表

### 4.1 帳號與管理（後端：成員 4）

| 方法 | 路徑 | 角色 | 畫面 | 說明 |
|---|---|---|---|---|
| POST | /auth/register | 公開 | S-01 | 註冊，球場方註冊後狀態為 pending |
| POST | /auth/login | 公開 | S-01 | 登入取得 token |
| GET | /levels | 公開 | S-02 | 分級清單 |
| GET | /me | 已登入 | S-02 | 目前使用者 |
| PUT | /me | 已登入 | S-02 | 更新暱稱與分級 |
| GET | /me/credit | player | S-11 | 信譽分數與扣分紀錄 |
| GET | /admin/users | admin | S-15、S-16 | 使用者列表，可用 role、status、q 篩選 |
| PUT | /admin/users/{id}/status | admin | S-15、S-16 | 審核（pending 改 active）或停權 |
| POST | /admin/users/{id}/credit-adjust | admin | S-16 | 調整信譽，建立 admin_adjust 紀錄 |
| POST·PUT·DELETE | /admin/levels | admin | S-17 | 新增、修改、刪除分級；有人使用時刪除回 409 |

### 4.2 球場與搜尋（後端：成員 3）

| 方法 | 路徑 | 角色 | 畫面 | 說明 |
|---|---|---|---|---|
| GET | /venues | 已登入 | S-03 | 搜尋球場：q、lat、lng、page；帶 lat、lng 時依距離由近到遠排序 |
| GET | /venues/{id} | 已登入 | S-04 | 球場詳情與場地清單 |
| GET | /venues/{id}/slots | 已登入 | S-04 | 某日的時段：date，預設只回 open |
| GET | /me/venues | venue_owner | S-12 | 我的球場 |
| POST·PUT | /venues | venue_owner | S-12 | 新增、修改球場，需為擁有者 |
| POST·PUT | /courts | venue_owner | S-12 | 新增、修改場地（POST /venues/{id}/courts、PUT /courts/{id}） |
| POST | /courts/{id}/slots | venue_owner | S-13 | 新增時段與價格 |
| PUT·DELETE | /slots/{id} | venue_owner | S-13 | 修改價格或開關；已預約的時段不可修改，只能刪 open 的 |

### 4.3 預約（後端：成員 3）

| 方法 | 路徑 | 角色 | 畫面 | 說明 |
|---|---|---|---|---|
| POST | /reservations | player | S-05 | 預約時段 |
| GET | /me/reservations | player | S-06 | 我的預約 |
| GET | /reservations/{id} | player、venue_owner | S-06、S-14 | 預約詳情，需為預約者或該球場的球場方 |
| DELETE | /reservations/{id} | player | S-06 | 取消預約，需為預約者 |
| GET | /venue-owner/reservations | venue_owner | S-14 | 球場方的預約清單：venue_id、date、status |
| PATCH | /reservations/{id}/pay-status | venue_owner | S-14 | 更新付款狀態 |
| PATCH | /reservations/{id}/attendance | venue_owner | S-14 | 確認預約者到場或未到 |

### 4.4 零打邀約（後端：成員 4）

| 方法 | 路徑 | 角色 | 畫面 | 說明 |
|---|---|---|---|---|
| POST | /invitations | player | S-07 | 以自己的預約發起邀約單 |
| GET | /invitations | player | S-08 | 邀約列表：date、level_id、lat、lng、page；預設只回開放報名的 |
| GET | /invitations/{id} | player | S-09 | 邀約詳情與參加者（只顯示暱稱與分級） |
| GET | /me/invitations | player | S-06 | 我發起的與我參加的 |
| POST | /invitations/{id}/join | player | S-09 | 報名 |
| DELETE | /invitations/{id}/join | player | S-09 | 退出，只能在開放報名時 |
| POST | /invitations/{id}/cancel | player（發起人） | S-09 | 取消邀約單，只能在開放報名時 |
| POST | /invitations/{id}/attendance | player（發起人） | S-10 | 確認參加者出席 |
| PATCH | /invitations/{id}/participants/{user_id}/pay-status | player（發起人） | S-10 | 更新參加者付款狀態（期末） |
| POST | /admin/invitations/{id}/settle | admin | 無 | 手動結算，期中用，期末改由排程（成員 3）呼叫 |

## 5. 重點端點範例

這些範例也是前端的 mock 資料來源。

### 5.1 註冊與登入

POST /auth/register 請求：

```json
{ "account": "ann", "password": "secret123", "nickname": "Ann", "role": "player", "level_id": 3 }
```

回應 201（球場方註冊時 status 為 pending）：

```json
{ "id": 7, "account": "ann", "nickname": "Ann", "role": "player", "status": "active", "level_id": 3, "credit_score": 100 }
```

POST /auth/login 回應 200：

```json
{ "access_token": "<JWT>", "token_type": "bearer", "user": { "id": 7, "nickname": "Ann", "role": "player" } }
```

### 5.2 搜尋球場

GET /venues?lat=24.9676&lng=121.1945&q=示範 回應 200，distance_km 只在帶 lat 與 lng 時出現：

```json
{
  "items": [
    { "id": 3, "name": "示範羽球館", "address": "桃園市示範路 1 號", "latitude": 24.9651, "longitude": 121.1910, "distance_km": 0.5, "min_price": 300 }
  ],
  "page": 1, "page_size": 20, "total": 1
}
```

### 5.3 預約與取消

POST /reservations 請求 `{"slot_id": 45}`，回應 201：

```json
{
  "id": 18, "status": "active", "pay_status": "unpaid", "total_fee": 1200, "invitation_id": null,
  "slot": { "id": 45, "date": "2026-11-20", "start_time": "19:00", "end_time": "21:00", "court_no": "A1",
            "venue": { "id": 3, "name": "示範羽球館" } }
}
```

可能的錯誤：SLOT_TAKEN、SLOT_NOT_OPEN、CREDIT_TOO_LOW。

DELETE /reservations/18 回應 200：

```json
{ "id": 18, "status": "cancelled", "late_cancel": true, "penalty_points": 10 }
```

可能的錯誤：RESERVATION_NOT_ACTIVE、RESERVATION_HAS_LOCKED_INVITATION、FORBIDDEN。

### 5.4 發起邀約

POST /invitations 請求（settle_at 由伺服器計算）：

```json
{ "reservation_id": 18, "title": "週五晚間零打", "max_players": 8, "min_level_id": 2, "max_level_id": 4 }
```

回應 201，是邀約摘要物件，GET /invitations 的每一筆也是這個格式：

```json
{
  "id": 12, "title": "週五晚間零打", "status": "open",
  "venue": { "id": 3, "name": "示範羽球館" }, "court_no": "A1",
  "slot": { "date": "2026-11-20", "start_time": "19:00", "end_time": "21:00" },
  "max_players": 8, "current_count": 1,
  "min_level": { "id": 2, "name": "初階" }, "max_level": { "id": 4, "name": "中高階" },
  "settle_at": "2026-11-20T17:00:00+08:00",
  "total_fee": 1200, "per_person_fee": 1200,
  "host": { "nickname": "Ann" }
}
```

可能的錯誤：INVITATION_EXISTS、INVITATION_TOO_LATE、RESERVATION_NOT_ACTIVE、FORBIDDEN。

### 5.5 邀約詳情、報名與退出

GET /invitations/12 在摘要物件上多了參加者與我的狀態，my_status 為 not_joined、joined 或 host：

```json
{
  "id": 12, "status": "open", "current_count": 3, "per_person_fee": 400,
  "participants": [
    { "nickname": "Ann", "level": "中階", "is_host": true },
    { "nickname": "Bob", "level": "初階", "is_host": false }
  ],
  "my_status": "not_joined"
}
```

POST /invitations/12/join 不需要 body，回應 200：

```json
{ "id": 12, "current_count": 4, "per_person_fee": 300, "my_status": "joined" }
```

可能的錯誤：INVITATION_CLOSED、INVITATION_FULL、ALREADY_JOINED、LEVEL_NOT_ALLOWED、CREDIT_TOO_LOW。DELETE /invitations/12/join 回應 204，可能的錯誤：INVITATION_LOCKED、HOST_CANNOT_LEAVE。

### 5.6 確認出席

POST /invitations/12/attendance 請求，marks 必須涵蓋除發起人之外的所有參加者：

```json
{ "marks": [ { "user_id": 9, "result": "attended" }, { "user_id": 11, "result": "no_show" } ] }
```

回應 200：

```json
{ "status": "completed", "penalties": [ { "user_id": 11, "type": "participant_no_show", "points": 10 } ] }
```

可能的錯誤：FORBIDDEN、ATTENDANCE_NOT_ALLOWED_YET、ALREADY_CONFIRMED、VALIDATION_ERROR。重複送出不會重複扣分。

PATCH /reservations/18/attendance（球場方確認預約者本人）請求 `{"result": "no_show"}`，回應 200：

```json
{ "id": 18, "status": "no_show", "penalty": { "type": "host_no_show", "points": 20 } }
```

### 5.7 管理員操作

PUT /admin/users/{id}/status 請求 `{"status": "active"}`。POST /admin/users/{id}/credit-adjust 請求，delta 正數為加分、負數為扣分：

```json
{ "delta": 5, "reason": "申訴成功" }
```

## 6. 前端使用提醒

- 後端完成前，把第 5 章的範例當 mock 資料；完成後把 mock 換成真的 API，畫面不用改。
- 前端的資料型別請用後端產生的 OpenAPI 檔產生，避免欄位名稱對不上。
- 錯誤碼轉提示文字的對照，見 [02 需求規格與畫面清單](02-requirements.md) 第 3 章。
