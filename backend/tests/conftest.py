import pytest
from fastapi.testclient import TestClient

from app.main import app

# 接真資料庫的 fixture（db、api 等），見 tests/dbtools.py
from tests.dbtools import api, db, session_factory, test_engine  # noqa: E402, F401

API = "/api/v1"


@pytest.fixture
def client():
    return TestClient(app)


def headers(role: str = "player") -> dict:
    return {"Authorization": "Bearer test", "X-Mock-Role": role}
