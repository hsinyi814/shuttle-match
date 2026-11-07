"""目前使用者與角色檢查。

骨架階段不驗 JWT：沒帶 Authorization 回 401；帶任何 Bearer 都視為假使用者，
可用 X-Mock-Role（player／venue_owner／admin）切換角色，方便測 403。
成員 4 實作 JWT 時，只需替換 get_current_user。
"""
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Header

from app.errors import AppError

Role = Literal["player", "venue_owner", "admin"]

_MOCK_USERS = {
    "player": ("Ann", 7),
    "venue_owner": ("示範球場方", 2),
    "admin": ("管理員", 1),
}


@dataclass
class CurrentUser:
    id: int
    nickname: str
    role: Role


def get_current_user(
    authorization: str | None = Header(default=None),
    x_mock_role: str = Header(default="player"),
) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError("AUTH_REQUIRED")
    role = x_mock_role if x_mock_role in _MOCK_USERS else "player"
    nickname, user_id = _MOCK_USERS[role]
    return CurrentUser(id=user_id, nickname=nickname, role=role)  # type: ignore[arg-type]


def require_roles(*roles: Role):
    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise AppError("FORBIDDEN")
        return user

    return checker
