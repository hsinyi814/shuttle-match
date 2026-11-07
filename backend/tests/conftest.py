import pytest
from fastapi.testclient import TestClient

from app.main import app

API = "/api/v1"


@pytest.fixture
def client():
    return TestClient(app)


def headers(role: str = "player") -> dict:
    return {"Authorization": "Bearer test", "X-Mock-Role": role}
