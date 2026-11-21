-- 測試專用：複製自 docs/03-database.md 第 2 章（PR #12 docs/resolve-conflicts 版）。
-- 不是 migration。成員 3 的 Alembic migration 合併進 main 後，conftest 改用 alembic upgrade head，並刪除本檔。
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
  points INT NOT NULL,              -- 分數變動值：扣分為負數，admin_adjust 可正可負
  reason VARCHAR(200),              -- 只有 admin_adjust 填寫
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_penalty_once ON penalties (user_id, type, COALESCE(invitation_id, 0), COALESCE(reservation_id, 0)) WHERE type <> 'admin_adjust';

CREATE INDEX ix_slots_court_date ON time_slots (court_id, slot_date);
CREATE INDEX ix_invitations_status_settle ON invitations (status, settle_at);
CREATE INDEX ix_participations_user ON participations (user_id);
