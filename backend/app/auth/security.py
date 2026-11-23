"""密碼雜湊與 JWT（NFR-02）。

- 密碼用 argon2 雜湊；bcrypt 只取前 72 bytes，中文長密碼會被截斷，所以不用。
- token 只放 sub（使用者 id）、iat、exp，不放角色與狀態；
  每次請求由 get_current_user 重讀 users，角色與停權以資料庫為準（PR #12 決議 #15）。
"""
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import settings
from app.errors import AppError

ALGORITHM = "HS256"

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# 帳號不存在時也驗證一次，讓「帳號不存在」和「密碼錯」的回應時間差不多
DUMMY_HASH = hash_password("dummy-password-for-timing")


def create_access_token(user_id: int, expires_minutes: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    minutes = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """解開 token 取得使用者 id；過期、簽章不符、格式錯誤一律回 AUTH_REQUIRED。"""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        return int(payload["sub"])
    except (jwt.PyJWTError, ValueError, TypeError):
        raise AppError("AUTH_REQUIRED") from None
