"""接真資料庫的測試工具（成員 3）。

tests/conftest.py 已經 import 這些 fixture，測試函式直接寫參數 db、api 就能用。

- 測試資料庫：TEST_DATABASE_URL；沒設定時用 DATABASE_URL 的資料庫名稱加 _test
  （例如 badminton → badminton_test），不存在會自動建立，不會動到開發用的資料。
- 資料表由 alembic upgrade head 建立，所以 migration 也一起被測到。
- 每個測試開始前清空所有資料表，再放回五個分級。
"""
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

import app.auth.models  # noqa: F401
import app.invitations.models  # noqa: F401
import app.penalties.models  # noqa: F401
import app.reservations.models  # noqa: F401
import app.venues.models  # noqa: F401
from app.config import settings
from app.database import get_db
from app.deps import CurrentUser, get_current_user
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent

ALL_TABLES = "penalties, participations, invitations, reservations, time_slots, courts, venues, users, levels"


def _test_url():
    url = make_url(os.environ.get("TEST_DATABASE_URL") or settings.database_url)
    if not os.environ.get("TEST_DATABASE_URL"):
        url = url.set(database=f"{url.database}_test")
    # 測試會清空資料庫，只允許名稱以 _test 結尾的
    if not (url.database or "").endswith("_test"):
        raise RuntimeError("測試資料庫的名稱必須以 _test 結尾")
    return url


def _create_database_if_missing(url) -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


def alembic_config(url) -> Config:
    """指向測試資料庫的 alembic 設定；configparser 會把 % 當插值符號，所以要跳脫。"""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    return config


@pytest.fixture(scope="session")
def test_engine():
    url = _test_url()
    _create_database_if_missing(url)
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(url), "head")
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine):
    return sessionmaker(bind=test_engine, autoflush=False)


@pytest.fixture
def db(test_engine, session_factory) -> Iterator[Session]:
    """乾淨的資料庫（只有五個分級）與一個 Session，用來準備資料與檢查結果。"""
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {ALL_TABLES} RESTART IDENTITY CASCADE"))
        conn.execute(text(
            "INSERT INTO levels (name, sort_order) VALUES "
            "('新手', 1), ('初階', 2), ('中階', 3), ('中高階', 4), ('高階', 5)"
        ))
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


class Api:
    """打 API 用：as_user(user) 之後的請求都以該使用者身分送出。"""

    def __init__(self, client: TestClient):
        self.client = client

    def as_user(self, user) -> TestClient:
        current = CurrentUser(id=user.id, nickname=user.nickname, role=user.role)
        app.dependency_overrides[get_current_user] = lambda: current
        return self.client


@pytest.fixture
def api(db, session_factory) -> Iterator[Api]:
    """API 改用測試資料庫；登入身分用 api.as_user(user) 指定，不經過 JWT。"""

    def _get_test_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db
    try:
        yield Api(TestClient(app))
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
