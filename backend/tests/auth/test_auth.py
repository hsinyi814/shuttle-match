"""登入與信譽的基本測試。註冊、分級、個人資料見 test_register_me.py；管理員見 test_admin.py。"""
from tests.conftest import API, headers


def test_login_returns_token_and_user(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "secret123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer" and r.json()["user"]["role"] == "player"


def test_login_wrong_password(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "wrong"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"


def test_credit_matches_docs_example(client):
    r = client.get(f"{API}/me/credit", headers=headers())
    assert r.status_code == 200
    data = r.json()
    assert data["credit_score"] == 85
    late_cancel, adjust = data["penalties"]
    # docs/04 5.8：扣分為負數，只有 admin_adjust 有 reason
    assert late_cancel["points"] == -10 and late_cancel["reason"] is None
    assert adjust["type"] == "admin_adjust" and adjust["points"] == 5 and adjust["reason"] == "申訴成功"
