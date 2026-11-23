"""get_current_user 與登入（決議 #14、#15；BR-13、BR-14；NFR-02）。"""
import pytest
from sqlalchemy import text

from app.auth.security import create_access_token, decode_access_token
from tests.conftest import API, PASSWORD, bearer, headers

ME = f"{API}/me"


def _login(client, account, password=PASSWORD):
    return client.post(f"{API}/auth/login", json={"account": account, "password": password})


def _set_user(db, user_id, **cols):
    sets = ", ".join(f"{k} = :{k}" for k in cols)
    db.execute(text(f"UPDATE users SET {sets} WHERE id = :id"), {**cols, "id": user_id})
    db.commit()


# ---- get_current_user：401 ----

@pytest.mark.parametrize(
    "auth_header",
    [None, "test", "Basic abc", "Bearer", "Bearer ", "Bearer not.a.jwt"],
)
def test_bad_authorization_returns_401(client, auth_header):
    h = {} if auth_header is None else {"Authorization": auth_header}
    r = client.get(ME, headers=h)
    assert r.status_code == 401
    assert r.json() == {"code": "AUTH_REQUIRED", "message": "請先登入", "details": {}}


def test_expired_token_returns_401(client):
    h = {"Authorization": f"Bearer {create_access_token(7, expires_minutes=-1)}"}
    assert client.get(ME, headers=h).json()["code"] == "AUTH_REQUIRED"


def test_token_of_missing_user_returns_401(client):
    r = client.get(ME, headers=bearer(999))
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"


# ---- get_current_user：帳號狀態（每次請求重讀，決議 #15） ----

def test_suspended_user_token_returns_403(client):
    r = client.get(ME, headers=bearer(21))
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_SUSPENDED"


def test_pending_user_token_returns_403(client):
    r = client.get(ME, headers=bearer(20))
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_PENDING"


def test_suspension_takes_effect_on_next_request(client, db):
    token = _login(client, "ann").json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get(ME, headers=h).status_code == 200

    _set_user(db, 7, status="suspended")
    r = client.get(ME, headers=h)  # 同一個還沒過期的 token
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_SUSPENDED"

    _set_user(db, 7, status="active")  # 解除停權後恢復
    assert client.get(ME, headers=h).status_code == 200


def test_role_comes_from_database_not_header(client, db):
    h = {**headers("player"), "X-Mock-Role": "admin"}
    r = client.get(f"{API}/admin/users", headers=h)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"

    _set_user(db, 7, role="admin")  # 同一個 token，角色以資料庫為準
    assert client.get(f"{API}/admin/users", headers=headers("player")).status_code == 200


def test_each_role_token_passes_role_check(client):
    assert client.get(f"{API}/admin/users", headers=headers("admin")).status_code == 200
    assert client.get(f"{API}/me/venues", headers=headers("venue_owner")).status_code == 200
    assert client.get(f"{API}/me/venues", headers=headers("player")).status_code == 403


# ---- 登入（決議 #14） ----

def test_login_success_returns_usable_token(client):
    r = _login(client, "ann")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"] == {"id": 7, "nickname": "Ann", "role": "player"}
    assert decode_access_token(body["access_token"]) == 7
    me = client.get(ME, headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200


def test_wrong_password_and_unknown_account_look_the_same(client):
    wrong = _login(client, "ann", "wrong-password")
    unknown = _login(client, "nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"


@pytest.mark.parametrize("account,code", [("pending", "ACCOUNT_PENDING"), ("banned", "ACCOUNT_SUSPENDED")])
def test_blocked_account_cannot_login(client, account, code):
    r = _login(client, account)
    assert r.status_code == 403
    assert r.json()["code"] == code
    assert "access_token" not in r.json()


@pytest.mark.parametrize("account", ["pending", "banned"])
def test_blocked_account_with_wrong_password_does_not_reveal_status(client, account):
    r = _login(client, account, "wrong-password")
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"


def test_approved_owner_can_login_after_review(client, db):
    assert _login(client, "pending").json()["code"] == "ACCOUNT_PENDING"
    _set_user(db, 20, status="active")  # 管理員審核通過
    r = _login(client, "pending")
    assert r.status_code == 200 and r.json()["user"]["role"] == "venue_owner"


def test_login_missing_fields_is_validation_error(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
