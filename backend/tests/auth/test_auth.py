"""登入的基本測試。註冊、分級、個人資料見 test_register_me.py；管理員見 test_admin.py；信譽見 test_credit.py。"""
from tests.conftest import API, headers


def test_login_returns_token_and_user(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "secret123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer" and r.json()["user"]["role"] == "player"


def test_login_wrong_password(client):
    r = client.post(f"{API}/auth/login", json={"account": "ann", "password": "wrong"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"
