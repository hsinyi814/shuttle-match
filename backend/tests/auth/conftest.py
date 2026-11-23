"""帳號測試：在成員 3 的 db（清空、只有分級）之上放種子使用者（見 tests/conftest.py）。"""
import pytest

from tests.conftest import seed_users


@pytest.fixture
def db(db, _password_hash):
    seed_users(db, _password_hash)
    return db


@pytest.fixture(autouse=True)
def _seeded(db):
    """每個測試都先清空並放種子使用者；有些併發測試只用 session_factory，不直接要 db。"""
