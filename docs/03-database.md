# 羽球零打預約平台：資料庫與規則設計

2026-11-06。給兩位後端實作用。規則來自 [02 需求規格與畫面清單](02-requirements.md) 的 BR-01 到 BR-15，模組與時程見 [01 總實作計畫書](01-plan.md)。資料表和約束凍結後，任何修改都要開 PR。

## 1. 資料表

關聯：levels 對多位 users，也對多張 invitations 的接受範圍；users（球場方）擁有多個 venues，venues 有多個 courts，courts 有多個 time_slots；users 有多筆 reservations，一個 time_slot 同時只能有一筆有效 reservation；一筆 reservation 最多一張 invitation，一張 invitation 有多筆 participations；users 有多筆 penalties。

| 資料表 | 欄位 | 說明 |
|---|---|---|
| levels | id、name（唯一）、description、sort_order（唯一） | 分級 |
| users | id、account（唯一）、password_hash、nickname、role（player／venue_owner／admin）、level_id（可空）、credit_score（預設 100）、status（active／pending／suspended）、created_at | 使用者。表名用 users，因為 user 是 PostgreSQL 保留字 |
| venues | id、owner_id、name、address、latitude、longitude、open_hours、phone | 球場 |
| courts | id、venue_id、court_no、floor_type、status（active／closed） | 場地；同球場內編號唯一 |
| time_slots | id、court_id、slot_date、start_time、end_time、price、status（open／booked／closed） | 可預約時段；同場地、日期、開始時間唯一 |
| reservations | id、user_id、slot_id、total_fee、pay_status（unpaid／paid）、status（active／cancelled／completed／no_show）、created_at、cancelled_at | 預約；同一時段只能有一筆狀態不是 cancelled 的 |
| invitations | id、reservation_id（唯一）、title、max_players（2 到 20）、min_level_id、max_level_id、settle_at、locked_headcount、locked_at、status（open／locked／completed／cancelled）、created_at | 零打邀約單 |
| participations | id、invitation_id、user_id、joined_at、attend_status（registered／attended／no_show）、pay_status | 報名紀錄；同邀約單同一人唯一；發起人也有一筆 |
| penalties | id、user_id、invitation_id（可空）、reservation_id（可空）、type（participant_no_show／host_no_show／late_cancel／admin_adjust）、points、created_at | 扣分紀錄；除 admin_adjust 外，同一事件同一人只能一筆 |

## 2. DDL（PostgreSQL）

```sql
CREATE TABLE levels (
  id SERIAL PRIMARY KEY,
  name VARCHAR(20) NOT NULL UNIQUE,
  description VARCHAR(200),
  sort_order INT NOT NULL UNIQUE
);

CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  account VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  nickname VARCHAR(30) NOT NULL,
  role VARCHAR(20) NOT NULL CHECK (role IN ('player','venue_owner','admin')),
  level_id INT REFERENCES levels(id),
  credit_score INT NOT NULL DEFAULT 100,
  status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active','pending','suspended')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE venues (
  id SERIAL PRIMARY KEY,
  owner_id INT NOT NULL REFERENCES users(id),
  name VARCHAR(100) NOT NULL,
  address VARCHAR(200) NOT NULL,
  latitude NUMERIC(9,6) NOT NULL,
  longitude NUMERIC(9,6) NOT NULL,
  open_hours VARCHAR(100),
  phone VARCHAR(30)
);

CREATE TABLE courts (
  id SERIAL PRIMARY KEY,
  venue_id INT NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
  court_no VARCHAR(20) NOT NULL,
  floor_type VARCHAR(30),
  status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active','closed')),
  UNIQUE (venue_id, court_no)
);

CREATE TABLE time_slots (
  id SERIAL PRIMARY KEY,
  court_id INT NOT NULL REFERENCES courts(id) ON DELETE CASCADE,
  slot_date DATE NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  price INT NOT NULL CHECK (price >= 0),
  status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','booked','closed')),
  CHECK (end_time > start_time),
  UNIQUE (court_id, slot_date, start_time)
);

CREATE TABLE reservations (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL REFERENCES users(id),
  slot_id INT NOT NULL REFERENCES time_slots(id),
  total_fee INT NOT NULL CHECK (total_fee >= 0),
  pay_status VARCHAR(20) NOT NULL DEFAULT 'unpaid' CHECK (pay_status IN ('unpaid','paid')),
  status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active','cancelled','completed','no_show')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  cancelled_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX uq_reservation_slot_live ON reservations (slot_id) WHERE status <> 'cancelled';

CREATE TABLE invitations (
  id SERIAL PRIMARY KEY,
  reservation_id INT NOT NULL UNIQUE REFERENCES reservations(id),
  title VARCHAR(50) NOT NULL,
  max_players INT NOT NULL CHECK (max_players BETWEEN 2 AND 20),
  min_level_id INT NOT NULL REFERENCES levels(id),
  max_level_id INT NOT NULL REFERENCES levels(id),
  settle_at TIMESTAMPTZ NOT NULL,
  locked_headcount INT,
  locked_at TIMESTAMPTZ,
  status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','locked','completed','cancelled')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE participations (
  id SERIAL PRIMARY KEY,
  invitation_id INT NOT NULL REFERENCES invitations(id) ON DELETE CASCADE,
  user_id INT NOT NULL REFERENCES users(id),
  joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  attend_status VARCHAR(20) NOT NULL DEFAULT 'registered' CHECK (attend_status IN ('registered','attended','no_show')),
  pay_status VARCHAR(20) NOT NULL DEFAULT 'unpaid' CHECK (pay_status IN ('unpaid','paid')),
  UNIQUE (invitation_id, user_id)
);

CREATE TABLE penalties (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL REFERENCES users(id),
  invitation_id INT REFERENCES invitations(id),
  reservation_id INT REFERENCES reservations(id),
  type VARCHAR(30) NOT NULL CHECK (type IN ('participant_no_show','host_no_show','late_cancel','admin_adjust')),
  points INT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_penalty_once ON penalties (user_id, type, COALESCE(invitation_id, 0), COALESCE(reservation_id, 0)) WHERE type <> 'admin_adjust';

CREATE INDEX ix_slots_court_date ON time_slots (court_id, slot_date);
CREATE INDEX ix_invitations_status_settle ON invitations (status, settle_at);
CREATE INDEX ix_participations_user ON participations (user_id);
```

種子資料：levels 五級（新手、初階、中階、中高階、高階，sort_order 1 到 5）；一組管理員帳號、一組已審核的球場方帳號與一間示範球場（含場地與時段）、數個球友帳號。

## 3. 狀態轉換

預約：

| 目前 | 事件 | 條件 | 結果 |
|---|---|---|---|
| active | 球友取消 | 開打前；邀約單未鎖定 | cancelled，時段回到 open，邀約單同步取消；24 小時內取消扣分 |
| active | 球場方確認到場 | 開打後 | completed |
| active | 球場方確認未到 | 開打後 | no_show，預約者扣分 |

邀約單：

| 目前 | 事件 | 條件 | 結果 |
|---|---|---|---|
| open | 報名、退出 | 符合報名條件；發起人不能退出 | 參加者增減 |
| open | 發起人取消 | 無 | cancelled，預約保留 |
| open | 預約被取消 | 無 | cancelled |
| open | 結算 | 到 settle_at | locked，寫入鎖定人數 |
| locked | 發起人確認出席 | 已過開打時間 | completed |

鎖定後的邀約單不能取消，其預約也不能取消。

## 4. 規則演算法

每人應付（例：場地費 1200 元、3 人，每人 400；1000 元、3 人，每人 334）：

```
per_person_fee(invitation):
  if invitation.status in (locked, completed): n = invitation.locked_headcount
  else: n = count(participations of invitation)
  return ceil(reservation.total_fee / n)
```

預約：

```
book(user, slot_id):
  begin transaction
    require user.status == active and user.credit_score >= CREDIT_MIN_TO_BOOK
    slot = select time_slots where id = slot_id for update
    require slot.status == open        # 否則 SLOT_TAKEN
    insert reservation(total_fee = slot.price, status = active)   # 唯一索引是最後防線
    slot.status = booked
  commit
```

取消預約：

```
cancel_reservation(user, reservation_id, now):
  begin transaction
    r = select reservation for update; require r.user_id == user.id and r.status == active
    inv = invitation of r
    if inv and inv.status == locked: error RESERVATION_HAS_LOCKED_INVITATION
    if inv and inv.status == open: inv.status = cancelled
    r.status = cancelled; r.cancelled_at = now; slot.status = open
    if now > slot.start - CANCEL_DEADLINE_HOURS:
      apply_penalty(user, late_cancel, PENALTY_LATE_CANCEL, reservation = r)
  commit
```

發起邀約：

```
create_invitation(host, reservation_id, params):
  begin transaction
    r = reservation; require r.user_id == host.id and r.status == active
    require no invitation exists for r                     # INVITATION_EXISTS
    settle_at = slot.start - SETTLE_HOURS; require now < settle_at   # INVITATION_TOO_LATE
    require 2 <= max_players <= 20 and min_level <= max_level
    insert invitation(status = open, settle_at)
    insert participation(invitation, host)
  commit
```

報名與退出：

```
join(user, invitation_id):
  begin transaction
    inv = select invitation for update
    require user.status == active and user.credit_score >= CREDIT_MIN_TO_BOOK
    require inv.status == open                       # INVITATION_CLOSED
    require count(participations) < inv.max_players  # INVITATION_FULL
    require inv.min_level.sort_order <= user.level.sort_order <= inv.max_level.sort_order
    insert participation                              # 重複報名由唯一約束擋下
  commit

leave(user, invitation_id):
  require inv.status == open                          # 否則 INVITATION_LOCKED
  require user is not the host                        # HOST_CANNOT_LEAVE
  delete participation
```

結算（排程每分鐘執行，重複執行不出錯）：

```
settle_due(now):
  ids = select id from invitations where status = open and settle_at <= now for update skip locked
  for each inv:
    inv.locked_headcount = count(participations)
    inv.locked_at = now
    inv.status = locked
```

出席確認與扣分：

```
confirm_attendance(host, invitation_id, marks):
  begin transaction
    inv = select invitation for update
    require host owns the reservation, inv.status == locked, now >= slot.start   # ATTENDANCE_NOT_ALLOWED_YET
    require marks cover every participant except the host
    for each participation except host:
      set attend_status from marks
      if no_show: apply_penalty(user, participant_no_show, PENALTY_PARTICIPANT, invitation = inv)
    inv.status = completed
  commit

confirm_host_attendance(owner, reservation_id, result):
  require owner owns the venue, reservation.status == active, now >= slot.start
  if attended: reservation.status = completed
  if no_show: reservation.status = no_show; apply_penalty(host, host_no_show, PENALTY_HOST, reservation)

apply_penalty(user, type, points, ref):
  insert into penalties on conflict do nothing
  if inserted: user.credit_score = max(0, user.credit_score - points)
```

## 5. 後端設定

| 環境變數 | 說明 | 預設 |
|---|---|---|
| DATABASE_URL | 資料庫連線 | 由 docker compose 提供 |
| JWT_SECRET | JWT 簽章密鑰 | 開發用固定值，不提交正式值 |
| JWT_EXPIRE_MINUTES | 登入有效期 | 720 |
| SETTLE_HOURS | 結算時間點（開打前幾小時） | 2 |
| CREDIT_INITIAL | 初始信譽 | 100 |
| CREDIT_MIN_TO_BOOK | 可預約與報名的最低信譽 | 60 |
| PENALTY_PARTICIPANT | 參加者爽約扣分 | 10 |
| PENALTY_HOST | 預約者爽約扣分 | 20 |
| PENALTY_LATE_CANCEL | 過晚取消扣分 | 10 |
| CANCEL_DEADLINE_HOURS | 免費取消期限 | 24 |

## 6. 設計決策

| 編號 | 決策 | 理由 |
|---|---|---|
| ADR-01 | 模組化單體 | 四人十三天，部署最簡單，模組邊界清楚 |
| ADR-02 | PostgreSQL 加部分唯一索引 | 交易、鎖列，並以資料庫約束防止重複預約與重複扣分 |
| ADR-03 | 每人金額不儲存，查詢時計算 | 避免與人數不一致；結算後用 locked_headcount |
| ADR-04 | 結算由排程掃描並以交易鎖定 | 簡單，重複執行不出錯 |
| ADR-05 | JWT 無狀態認證 | 前後端分離，實作簡單 |
| ADR-06 | 表名用複數，使用者表叫 users | 避開保留字 user |
