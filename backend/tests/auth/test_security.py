"""密碼雜湊與 JWT 的單元測試（NFR-02）。不需要資料庫。"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.auth.security import (
    ALGORITHM, create_access_token, decode_access_token, hash_password, verify_password,
)
from app.config import settings
from app.errors import AppError


def test_hash_is_not_plaintext_and_salted():
    h1, h2 = hash_password("secret123"), hash_password("secret123")
    assert "secret123" not in h1
    assert h1 != h2  # 每次加鹽不同


def test_verify_password():
    h = hash_password("secret123")
    assert verify_password("secret123", h)
    assert not verify_password("secret124", h)


def test_long_chinese_password_not_truncated():
    # 30 個中文字 = 90 bytes，超過 bcrypt 的 72 bytes 上限；只差最後一個字也要驗證失敗
    pw = "羽" * 29 + "球"
    h = hash_password(pw)
    assert verify_password(pw, h)
    assert not verify_password("羽" * 30, h)


def test_verify_garbage_hash_returns_false():
    assert not verify_password("secret123", "not-a-hash")


def test_token_roundtrip_has_only_sub():
    token = create_access_token(7)
    assert decode_access_token(token) == 7
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    assert set(payload) == {"sub", "iat", "exp"}  # 不放角色與狀態


def _assert_rejected(token: str):
    with pytest.raises(AppError) as e:
        decode_access_token(token)
    assert e.value.code == "AUTH_REQUIRED" and e.value.status == 401


def test_expired_token_rejected():
    _assert_rejected(create_access_token(7, expires_minutes=-1))


def test_wrong_secret_rejected():
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": "7", "exp": now + timedelta(minutes=5)}, "other-secret", algorithm=ALGORITHM)
    _assert_rejected(token)


def test_alg_none_rejected():
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": "1", "exp": now + timedelta(minutes=5)}, None, algorithm="none")
    _assert_rejected(token)


@pytest.mark.parametrize("payload", [{}, {"sub": "abc"}, {"sub": "7"}])
def test_missing_or_bad_claims_rejected(payload):
    # 沒有 exp、沒有 sub、sub 不是數字都拒絕
    if payload.get("sub") == "abc":
        payload = {**payload, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    token = jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)
    _assert_rejected(token)


def test_garbage_token_rejected():
    _assert_rejected("not.a.jwt")
