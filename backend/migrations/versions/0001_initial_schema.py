"""建立 9 張資料表、約束與索引（docs/03 第 2 章）

欄位與 docs/03 的 DDL 一致；約束與索引的名稱和 app/*/models.py 相同，
之後用 alembic revision --autogenerate 才不會多出不必要的差異。
兩個部分唯一索引（uq_reservation_slot_live、uq_penalty_once）在這裡手寫。

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-22
"""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = [
    """
    CREATE TABLE levels (
        id SERIAL PRIMARY KEY,
        name VARCHAR(20) NOT NULL UNIQUE,
        description VARCHAR(200),
        sort_order INT NOT NULL UNIQUE
    )
    """,
    """
    CREATE TABLE users (
        id SERIAL PRIMARY KEY,
        account VARCHAR(50) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        nickname VARCHAR(30) NOT NULL,
        role VARCHAR(20) NOT NULL,
        level_id INT REFERENCES levels(id),
        credit_score INT NOT NULL DEFAULT 100,
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT ck_users_role CHECK (role IN ('player','venue_owner','admin')),
        CONSTRAINT ck_users_status CHECK (status IN ('active','pending','suspended'))
    )
    """,
    """
    CREATE TABLE venues (
        id SERIAL PRIMARY KEY,
        owner_id INT NOT NULL REFERENCES users(id),
        name VARCHAR(100) NOT NULL,
        address VARCHAR(200) NOT NULL,
        latitude NUMERIC(9,6) NOT NULL,
        longitude NUMERIC(9,6) NOT NULL,
        open_hours VARCHAR(100),
        phone VARCHAR(30)
    )
    """,
    """
    CREATE TABLE courts (
        id SERIAL PRIMARY KEY,
        venue_id INT NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
        court_no VARCHAR(20) NOT NULL,
        floor_type VARCHAR(30),
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        CONSTRAINT uq_courts_venue_no UNIQUE (venue_id, court_no),
        CONSTRAINT ck_courts_status CHECK (status IN ('active','closed'))
    )
    """,
    """
    CREATE TABLE time_slots (
        id SERIAL PRIMARY KEY,
        court_id INT NOT NULL REFERENCES courts(id) ON DELETE CASCADE,
        slot_date DATE NOT NULL,
        start_time TIME NOT NULL,
        end_time TIME NOT NULL,
        price INT NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'open',
        CONSTRAINT ck_slots_price CHECK (price >= 0),
        CONSTRAINT ck_slots_status CHECK (status IN ('open','booked','closed')),
        CONSTRAINT ck_slots_time CHECK (end_time > start_time),
        CONSTRAINT uq_slots_court_date_start UNIQUE (court_id, slot_date, start_time)
    )
    """,
    """
    CREATE TABLE reservations (
        id SERIAL PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id),
        slot_id INT NOT NULL REFERENCES time_slots(id),
        total_fee INT NOT NULL,
        pay_status VARCHAR(20) NOT NULL DEFAULT 'unpaid',
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        cancelled_at TIMESTAMPTZ,
        CONSTRAINT ck_reservations_fee CHECK (total_fee >= 0),
        CONSTRAINT ck_reservations_pay CHECK (pay_status IN ('unpaid','paid')),
        CONSTRAINT ck_reservations_status CHECK (status IN ('active','cancelled','completed','no_show'))
    )
    """,
    # 同一時段只能有一筆有效預約（BR-01）
    "CREATE UNIQUE INDEX uq_reservation_slot_live ON reservations (slot_id) WHERE status <> 'cancelled'",
    """
    CREATE TABLE invitations (
        id SERIAL PRIMARY KEY,
        reservation_id INT NOT NULL UNIQUE REFERENCES reservations(id),
        title VARCHAR(50) NOT NULL,
        max_players INT NOT NULL,
        min_level_id INT NOT NULL REFERENCES levels(id),
        max_level_id INT NOT NULL REFERENCES levels(id),
        settle_at TIMESTAMPTZ NOT NULL,
        locked_headcount INT,
        locked_at TIMESTAMPTZ,
        status VARCHAR(20) NOT NULL DEFAULT 'open',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT ck_invitations_players CHECK (max_players BETWEEN 2 AND 20),
        CONSTRAINT ck_invitations_status CHECK (status IN ('open','locked','completed','cancelled'))
    )
    """,
    """
    CREATE TABLE participations (
        id SERIAL PRIMARY KEY,
        invitation_id INT NOT NULL REFERENCES invitations(id) ON DELETE CASCADE,
        user_id INT NOT NULL REFERENCES users(id),
        joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        attend_status VARCHAR(20) NOT NULL DEFAULT 'registered',
        pay_status VARCHAR(20) NOT NULL DEFAULT 'unpaid',
        CONSTRAINT uq_participation_once UNIQUE (invitation_id, user_id),
        CONSTRAINT ck_participations_attend CHECK (attend_status IN ('registered','attended','no_show')),
        CONSTRAINT ck_participations_pay CHECK (pay_status IN ('unpaid','paid'))
    )
    """,
    """
    CREATE TABLE penalties (
        id SERIAL PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id),
        invitation_id INT REFERENCES invitations(id),
        reservation_id INT REFERENCES reservations(id),
        type VARCHAR(30) NOT NULL,
        points INT NOT NULL,
        reason VARCHAR(200),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT ck_penalties_type
            CHECK (type IN ('participant_no_show','host_no_show','late_cancel','admin_adjust'))
    )
    """,
    # 除 admin_adjust 外，同一事件同一人只能扣分一次（BR-11）
    """
    CREATE UNIQUE INDEX uq_penalty_once ON penalties
        (user_id, type, COALESCE(invitation_id, 0), COALESCE(reservation_id, 0))
        WHERE type <> 'admin_adjust'
    """,
    "CREATE INDEX ix_slots_court_date ON time_slots (court_id, slot_date)",
    "CREATE INDEX ix_invitations_status_settle ON invitations (status, settle_at)",
    "CREATE INDEX ix_participations_user ON participations (user_id)",
]

TABLES_IN_DROP_ORDER = [
    "penalties",
    "participations",
    "invitations",
    "reservations",
    "time_slots",
    "courts",
    "venues",
    "users",
    "levels",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in TABLES_IN_DROP_ORDER:
        op.execute(f"DROP TABLE IF EXISTS {table}")
