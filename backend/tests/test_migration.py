"""第一支 migration：9 張表、約束與索引都建得起來，而且和 models 一致。"""
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import Base
from tests.dbtools import alembic_config

TABLES = {
    "levels", "users", "venues", "courts", "time_slots",
    "reservations", "invitations", "participations", "penalties",
}


def test_all_tables_exist(test_engine):
    assert TABLES <= set(inspect(test_engine).get_table_names())


def test_downgrade_to_base_and_upgrade_again(test_engine):
    """downgrade 要能把全部資料表拿掉，之後再 upgrade 回來（PR #41 審核建議）。"""
    config = alembic_config(test_engine.url)
    try:
        command.downgrade(config, "base")
        assert TABLES.isdisjoint(inspect(test_engine).get_table_names())
    finally:
        command.upgrade(config, "head")  # 不論成功與否都恢復，後面的測試才有資料表
    assert TABLES <= set(inspect(test_engine).get_table_names())


def test_partial_unique_indexes_exist(test_engine):
    with test_engine.connect() as conn:
        names = set(conn.scalars(text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")))
    assert {"uq_reservation_slot_live", "uq_penalty_once", "ix_slots_court_date",
            "ix_invitations_status_settle", "ix_participations_user"} <= names


# 手寫的部分唯一索引與運算式索引，alembic 的比對對這類索引不可靠，另外用上面的測試檢查
HANDWRITTEN_INDEXES = {"uq_reservation_slot_live", "uq_penalty_once"}


def _object_name(entry):
    obj = entry[1] if isinstance(entry, tuple) and len(entry) > 1 else None
    return getattr(obj, "name", None)


def test_migration_matches_models(test_engine):
    """migration 建出來的結構與 models 一致，之後 autogenerate 不會多出差異。"""
    with test_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert [d for d in diff if _object_name(d) not in HANDWRITTEN_INDEXES] == []


def test_penalties_has_reason_column(test_engine):
    columns = {c["name"] for c in inspect(test_engine).get_columns("penalties")}
    assert "reason" in columns


def test_only_one_live_reservation_per_slot(db):
    db.execute(text(
        "INSERT INTO users (account, password_hash, nickname, role) VALUES "
        "('o', 'x', 'O', 'venue_owner'), ('a', 'x', 'A', 'player'), ('b', 'x', 'B', 'player')"
    ))
    db.execute(text("INSERT INTO venues (owner_id, name, address, latitude, longitude) VALUES (1, 'V', 'A', 25, 121)"))
    db.execute(text("INSERT INTO courts (venue_id, court_no) VALUES (1, 'A1')"))
    db.execute(text(
        "INSERT INTO time_slots (court_id, slot_date, start_time, end_time, price) "
        "VALUES (1, '2030-01-01', '19:00', '21:00', 1200)"
    ))
    db.execute(text("INSERT INTO reservations (user_id, slot_id, total_fee, status) VALUES (2, 1, 1200, 'cancelled')"))
    db.execute(text("INSERT INTO reservations (user_id, slot_id, total_fee) VALUES (2, 1, 1200)"))
    db.commit()
    try:
        db.execute(text("INSERT INTO reservations (user_id, slot_id, total_fee) VALUES (3, 1, 1200)"))
        db.commit()
        raise AssertionError("第二筆有效預約應該被擋下")
    except IntegrityError:
        db.rollback()
