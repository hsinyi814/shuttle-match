"""共用測試設定。

資料庫與基本 fixture 用成員 3 的 tests/dbtools.py（PR #41）：
- test_engine：測試資料庫用 alembic upgrade head 建表（migration 一起被測到）
- db：每個測試前清空所有表，只放五個分級；api：以 api.as_user(user) 指定身分

成員 4 的測試（帳號、邀約）另外需要固定 id 的種子使用者與真的 JWT：
- seed_users(session)：放入 SEED_USERS 並補上分級說明；已經放過就略過
- client：TestClient，接測試資料庫，並先放種子使用者
- tests/auth、tests/invitations 的 conftest 把 db 換成「已放種子使用者」的版本
- headers(role) 回傳種子使用者的真 JWT：player＝7 Ann、venue_owner＝2、admin＝1
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.security import create_access_token, hash_password
from app.database import get_db
from app.main import app

# 接真資料庫的 fixture（db、api 等），見 tests/dbtools.py
from tests.dbtools import api, db, session_factory, test_engine  # noqa: E402, F401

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


@pytest.fixture(scope="session")
def _password_hash() -> str:
    return hash_password(PASSWORD)


def seed_users(session, password_hash: str) -> None:
    """放入種子使用者（固定 id）並補上分級說明；已經放過就略過。會 commit。"""
    if session.scalar(text("SELECT 1 FROM users WHERE id = 1")):
        return
    for i, name, desc, order in SEED_LEVELS:
        session.execute(
            text("UPDATE levels SET description = :d WHERE id = :id AND name = :n AND sort_order = :s"),
            {"d": desc, "id": i, "n": name, "s": order},
        )
    session.execute(
        text(
            "INSERT INTO users (id, account, password_hash, nickname, role, level_id, status) "
            "VALUES (:id, :account, :ph, :nickname, :role, :level_id, :status)"
        ),
        [
            {"id": i, "account": a, "ph": password_hash, "nickname": n, "role": r, "level_id": lv, "status": st}
            for i, a, n, r, lv, st in SEED_USERS
        ],
    )
    session.execute(text("SELECT setval('users_id_seq', (SELECT MAX(id) FROM users))"))
    session.commit()


@pytest.fixture
def client(db, session_factory, _password_hash):
    seed_users(db, _password_hash)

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
