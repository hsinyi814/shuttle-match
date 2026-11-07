from tests.conftest import API, headers


def test_missing_token_returns_unified_401(client):
    r = client.get(f"{API}/me")
    assert r.status_code == 401
    assert r.json() == {"code": "AUTH_REQUIRED", "message": "請先登入", "details": {}}


def test_wrong_role_returns_403(client):
    r = client.get(f"{API}/admin/users", headers=headers("player"))
    assert r.status_code == 403
    assert r.json()["code"] == "FORBIDDEN"


def test_validation_error_has_code_message_details(client):
    r = client.post(f"{API}/reservations", json={}, headers=headers())
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["fields"][0]["field"] == "slot_id"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
