"""註冊、分級清單、個人資料（任務 2；UC-01、UC-02；docs/04 4.1、5.1；BR-13；NFR-02）。"""
import threading

import pytest
from sqlalchemy import text

from app.auth import service as auth_service
from tests.conftest import API, bearer, headers

REGISTER = f"{API}/auth/register"
ME = f"{API}/me"
USER_KEYS = {"id", "account", "nickname", "role", "status", "level_id", "credit_score"}


def _body(**over):
    body = {"account": "newbie", "password": "secret123", "nickname": "Newbie", "role": "player", "level_id": 3}
    body.update(over)
    return body


def _login(client, account, password="secret123"):
    return client.post(f"{API}/auth/login", json={"account": account, "password": password})


def _db_user(db, account):
    return db.execute(text("SELECT * FROM users WHERE account = :a"), {"a": account}).mappings().one_or_none()


# ---- POST /auth/register ----

def test_register_player_matches_docs_example(client, db):
    r = client.post(REGISTER, json=_body())
    assert r.status_code == 201
    data = r.json()
    # docs/04 5.1 的回應欄位，不含 password_hash
    assert set(data) == USER_KEYS
    assert data["account"] == "newbie" and data["role"] == "player"
    assert data["status"] == "active" and data["level_id"] == 3 and data["credit_score"] == 100
    row = _db_user(db, "newbie")
    assert row["id"] == data["id"]
    # 密碼存 argon2 雜湊，不存明文
    assert row["password_hash"].startswith("$argon2") and "secret123" not in row["password_hash"]


def test_registered_player_can_login(client):
    client.post(REGISTER, json=_body())
    r = _login(client, "newbie")
    assert r.status_code == 200 and r.json()["user"]["nickname"] == "Newbie"
    assert _login(client, "newbie", "wrong-pass").json()["code"] == "INVALID_CREDENTIALS"


def test_register_venue_owner_is_pending_and_cannot_login(client):
    r = client.post(REGISTER, json=_body(account="court", role="venue_owner", level_id=None))
    assert r.status_code == 201 and r.json()["status"] == "pending"
    r = _login(client, "court")
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_PENDING"


def test_register_without_level(client):
    body = _body()
    del body["level_id"]
    r = client.post(REGISTER, json=body)
    assert r.status_code == 201 and r.json()["level_id"] is None


def test_register_duplicate_account(client):
    r = client.post(REGISTER, json=_body(account="ann"))
    assert r.status_code == 409 and r.json()["code"] == "ACCOUNT_EXISTS"


def test_register_duplicate_caught_by_unique_constraint(client, db, monkeypatch):
    """預查沒擋到（例如兩個請求同時進來）時，由 users.account 的唯一約束擋下，仍回 ACCOUNT_EXISTS。"""
    monkeypatch.setattr(auth_service, "_account_taken", lambda db, account: False)
    r = client.post(REGISTER, json=_body(account="ann"))
    assert r.status_code == 409 and r.json()["code"] == "ACCOUNT_EXISTS"
    assert db.scalar(text("SELECT count(*) FROM users WHERE account = 'ann'")) == 1


def test_concurrent_register_same_account_only_one_succeeds(client, db):
    n = 5
    barrier = threading.Barrier(n)
    codes: list[int] = []
    lock = threading.Lock()

    def worker(i):
        barrier.wait()
        r = client.post(REGISTER, json=_body(account="race", nickname=f"R{i}"))
        with lock:
            codes.append(r.status_code)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201] + [409] * (n - 1)
    assert db.scalar(text("SELECT count(*) FROM users WHERE account = 'race'")) == 1


def test_register_cannot_create_admin(client):
    r = client.post(REGISTER, json=_body(role="admin"))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_register_unknown_level_is_validation_error(client, db):
    r = client.post(REGISTER, json=_body(level_id=99))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert r.json()["details"]["fields"][0]["field"] == "level_id"
    assert _db_user(db, "newbie") is None


@pytest.mark.parametrize(
    "over, field",
    [
        ({"account": "ab"}, "account"),
        ({"account": "a" * 51}, "account"),
        ({"password": "12345"}, "password"),
        ({"nickname": ""}, "nickname"),
        ({"nickname": "   "}, "nickname"),
        ({"nickname": "n" * 31}, "nickname"),
    ],
)
def test_register_field_validation(client, over, field):
    r = client.post(REGISTER, json=_body(**over))
    assert r.status_code == 422
    assert field in [f["field"] for f in r.json()["details"]["fields"]]


def test_register_trims_nickname_but_not_password(client):
    r = client.post(REGISTER, json=_body(nickname="  Amy  ", password=" pass word "))
    assert r.json()["nickname"] == "Amy"
    assert _login(client, "newbie", " pass word ").status_code == 200
    assert _login(client, "newbie", "pass word").status_code == 401


# ---- GET /levels ----

def test_levels_public_and_sorted(client, db):
    # 新增一個排序在中間的分級，確認依 sort_order 而不是 id 排序
    db.execute(text("UPDATE levels SET sort_order = sort_order * 10"))
    db.execute(text("INSERT INTO levels (name, description, sort_order) VALUES ('進階新手', NULL, 15)"))
    db.commit()
    r = client.get(f"{API}/levels")
    assert r.status_code == 200
    data = r.json()
    assert [l["name"] for l in data] == ["新手", "進階新手", "初階", "中階", "中高階", "高階"]
    assert data[0] == {"id": 1, "name": "新手", "description": "剛開始接觸羽球", "sort_order": 10}
    assert data[1]["description"] is None


# ---- GET /me ----

def test_me_requires_login(client):
    assert client.get(ME).status_code == 401


def test_me_returns_db_values(client, db):
    db.execute(text("UPDATE users SET credit_score = 72 WHERE id = 7"))
    db.commit()
    r = client.get(ME, headers=headers())
    assert r.status_code == 200
    assert r.json() == {
        "id": 7, "account": "ann", "nickname": "Ann", "role": "player",
        "status": "active", "level_id": 3, "credit_score": 72,
    }


@pytest.mark.parametrize("role, user_id", [("admin", 1), ("venue_owner", 2)])
def test_me_other_roles(client, role, user_id):
    r = client.get(ME, headers=headers(role))
    assert r.json()["id"] == user_id and r.json()["role"] == role and r.json()["level_id"] is None


# ---- PUT /me ----

def test_update_me_level_only(client):
    r = client.put(ME, json={"level_id": 4}, headers=headers())
    assert r.status_code == 200
    assert r.json()["level_id"] == 4 and r.json()["nickname"] == "Ann"
    assert client.get(ME, headers=headers()).json()["level_id"] == 4


def test_update_me_nickname_only(client):
    r = client.put(ME, json={"nickname": "  安  "}, headers=headers())
    assert r.json()["nickname"] == "安" and r.json()["level_id"] == 3


def test_update_me_null_means_unchanged(client):
    r = client.put(ME, json={"nickname": None, "level_id": None}, headers=headers())
    assert r.status_code == 200 and r.json()["nickname"] == "Ann" and r.json()["level_id"] == 3


def test_update_me_first_self_rating(client):
    """venue_owner 等未自評的人也能設定分級；docs/04 4.1 的角色是「已登入」。"""
    new = client.post(REGISTER, json=_body(level_id=None)).json()
    h = bearer(new["id"])
    assert client.put(ME, json={"level_id": 1}, headers=h).json()["level_id"] == 1


def test_update_me_unknown_level(client, db):
    r = client.put(ME, json={"level_id": 99}, headers=headers())
    assert r.status_code == 422 and r.json()["details"]["fields"][0]["field"] == "level_id"
    assert db.scalar(text("SELECT level_id FROM users WHERE id = 7")) == 3


def test_update_me_cannot_change_other_fields(client, db):
    """role、status、credit_score 不在 MeUpdate 裡，帶了也不會改。"""
    r = client.put(ME, json={"role": "admin", "status": "active", "credit_score": 999, "nickname": "A2"}, headers=headers())
    assert r.status_code == 200
    row = db.execute(text("SELECT role, credit_score, nickname FROM users WHERE id = 7")).one()
    assert tuple(row) == ("player", 100, "A2")


def test_update_me_only_touches_self(client, db):
    client.put(ME, json={"nickname": "Bob2"}, headers=bearer(9))
    assert db.scalar(text("SELECT nickname FROM users WHERE id = 7")) == "Ann"
    assert db.scalar(text("SELECT nickname FROM users WHERE id = 9")) == "Bob2"


def test_update_me_requires_login(client):
    assert client.put(ME, json={"nickname": "x"}).status_code == 401


def test_update_me_validation(client):
    r = client.put(ME, json={"nickname": "   "}, headers=headers())
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
