from tests.conftest import API, headers


def test_register_player_is_active(client):
    body = {"account": "ann", "password": "secret123", "nickname": "Ann", "role": "player", "level_id": 3}
    r = client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "active" and data["credit_score"] == 100


def test_register_venue_owner_is_pending(client):
    body = {"account": "own", "password": "secret123", "nickname": "Own", "role": "venue_owner"}
    assert client.post(f"{API}/auth/register", json=body).json()["status"] == "pending"


def test_register_cannot_create_admin(client):
    body = {"account": "evil", "password": "secret123", "nickname": "E", "role": "admin"}
    assert client.post(f"{API}/auth/register", json=body).status_code == 422


def test_login_returns_token_and_user(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "secret123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer" and r.json()["user"]["role"] == "player"


def test_login_wrong_password(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "wrong"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"


def test_levels_has_five(client):
    assert len(client.get(f"{API}/levels").json()) == 5


def test_me_and_update(client):
    assert client.get(f"{API}/me", headers=headers()).json()["nickname"] == "Ann"
    r = client.put(f"{API}/me", json={"level_id": 4}, headers=headers())
    assert r.json()["level_id"] == 4


def test_credit_matches_docs_example(client):
    r = client.get(f"{API}/me/credit", headers=headers())
    assert r.status_code == 200
    data = r.json()
    assert data["credit_score"] == 85
    late_cancel, adjust = data["penalties"]
    # docs/04 5.8：扣分為負數，只有 admin_adjust 有 reason
    assert late_cancel["points"] == -10 and late_cancel["reason"] is None
    assert adjust["type"] == "admin_adjust" and adjust["points"] == 5 and adjust["reason"] == "申訴成功"


def test_level_errors(client):
    h = headers("admin")
    # 名稱或排序重複回 LEVEL_EXISTS
    r = client.post(f"{API}/admin/levels", json={"name": "新手", "sort_order": 9}, headers=h)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_EXISTS"
    r = client.post(f"{API}/admin/levels", json={"name": "傳奇", "sort_order": 1}, headers=h)
    assert r.json()["code"] == "LEVEL_EXISTS"
    r = client.put(f"{API}/admin/levels/2", json={"name": "新手", "sort_order": 2}, headers=h)
    assert r.json()["code"] == "LEVEL_EXISTS"
    # 仍被使用的分級不可刪除
    r = client.delete(f"{API}/admin/levels/1", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_IN_USE"


def test_admin_endpoints(client):
    h = headers("admin")
    assert client.get(f"{API}/admin/users", headers=h).json()["total"] == 2
    assert client.put(f"{API}/admin/users/7/status", json={"status": "suspended"}, headers=h).json()["status"] == "suspended"
    assert client.post(f"{API}/admin/users/7/credit-adjust", json={"delta": 5, "reason": "申訴成功"}, headers=h).status_code == 200
    assert client.post(f"{API}/admin/levels", json={"name": "傳奇", "sort_order": 6}, headers=h).status_code == 201
    assert client.delete(f"{API}/admin/levels/6", headers=h).status_code == 204
