"""共用測試設定。

get_current_user 每次請求都會讀 users，所以測試需要 PostgreSQL：
- 測試資料庫用 TEST_DATABASE_URL；沒設定時用 DATABASE_URL 同一台伺服器上的 badminton_test，
  不存在就建立。不會動到開發用的資料庫。
- 建表用 tests/sql/schema.sql（docs/03 的 DDL）。成員 3 的 migration 合併後改用 alembic upgrade head。
- 每個測試前清空所有表並重新放種子資料，測試之間互不影響。
- headers(role) 回傳種子使用者的真 JWT：player＝7 Ann、venue_owner＝2、admin＝1。
"""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.auth.security import create_access_token, hash_password
from app.config import settings
from app.database import get_db
from app.main import app

API = "/api/v1"
PASSWORD = "secret123"

# 種子使用者：(id, account, nickname, role, level_id, status)
SEED_USERS = [
    (1, "admin", "管理員", "admin", None, "active"),
    (2, "owner", "示範球場方", "venue_owner", None, "active"),
    (7, "ann", "Ann", "player", 3, "active"),
    (9, "bob", "Bob", "player", 2, "active"),
    (20, "pending", "待審球場方", "venue_owner", None, "pending"),
    (21, "banned", "停權球友", "player", 2, "suspended"),
]
ROLE_USER_IDS = {"admin": 1, "venue_owner": 2, "player": 7}

SEED_LEVELS = [
    (1, "新手", "剛開始接觸羽球", 1),
    (2, "初階", "能穩定對打", 2),
    (3, "中階", "具備基本戰術", 3),
    (4, "中高階", "攻守轉換熟練", 4),
    (5, "高階", "比賽等級", 5),
]

_TABLES = "penalties, participations, invitations, reservations, time_slots, courts, venues, users, levels"
_SCHEMA_SQL = Path(__file__).parent / "sql" / "schema.sql"


def _test_db_url():
    raw = os.environ.get("TEST_DATABASE_URL")
    if raw:
        return make_url(raw)
    return make_url(settings.database_url).set(database="badminton_test")


def _ensure_database(url) -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
            if not exists:
                conn.exec_driver_sql(f'CREATE DATABASE "{url.database}"')
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def _engine():
    url = _test_db_url()
    _ensure_database(url)
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        conn.exec_driver_sql("CREATE SCHEMA public")
        conn.exec_driver_sql(_SCHEMA_SQL.read_text(encoding="utf-8"))
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def _password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def session_factory(_engine, _password_hash):
    """清空並放入種子資料，回傳 sessionmaker。"""
    with _engine.begin() as conn:
        conn.exec_driver_sql(f"TRUNCATE {_TABLES} RESTART IDENTITY CASCADE")
        conn.execute(
            text("INSERT INTO levels (id, name, description, sort_order) VALUES (:id, :name, :d, :s)"),
            [{"id": i, "name": n, "d": d, "s": s} for i, n, d, s in SEED_LEVELS],
        )
        conn.execute(
            text(
                "INSERT INTO users (id, account, password_hash, nickname, role, level_id, status) "
                "VALUES (:id, :account, :ph, :nickname, :role, :level_id, :status)"
            ),
            [
                {"id": i, "account": a, "ph": _password_hash, "nickname": n, "role": r, "level_id": lv, "status": st}
                for i, a, n, r, lv, st in SEED_USERS
            ],
        )
        conn.exec_driver_sql("SELECT setval('levels_id_seq', (SELECT MAX(id) FROM levels))")
        conn.exec_driver_sql("SELECT setval('users_id_seq', (SELECT MAX(id) FROM users))")
    return sessionmaker(bind=_engine, autoflush=False)


@pytest.fixture
def db(session_factory):
    """直接操作測試資料庫（例如把帳號改成停權）。"""
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory):
    def _get_test_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def headers(role: str = "player") -> dict:
    return bearer(ROLE_USER_IDS[role])


def bearer(user_id: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}
