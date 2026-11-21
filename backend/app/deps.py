"""目前使用者與角色檢查。

驗 JWT 後每次請求都重讀 users（docs/04 第 1 章；PR #12 決議 #15）：
- 沒帶或格式不對的 Authorization、token 無效或過期、使用者不存在 → 401 AUTH_REQUIRED
- suspended → 403 ACCOUNT_SUSPENDED；pending → 403 ACCOUNT_PENDING
角色以資料庫為準，token 裡不放角色。讀 users 的部分在 auth.service，這裡不直接查表。
"""
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import AppError

Role = Literal["player", "venue_owner", "admin"]


@dataclass
class CurrentUser:
    id: int
    nickname: str
    role: Role


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentUser:
    # auth.service 也 import 本檔的 CurrentUser，放在函式裡 import 以避免循環
    from app.auth import service as auth_service
    from app.auth.security import decode_access_token

    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError("AUTH_REQUIRED")
    user_id = decode_access_token(token.strip())
    return auth_service.get_request_user(db, user_id)


def require_roles(*roles: Role):
    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise AppError("FORBIDDEN")
        return user

    return checker
