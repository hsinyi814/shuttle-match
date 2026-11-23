from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# 暱稱去掉前後空白後至少 1 字；密碼不去空白
Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class RegisterIn(BaseModel):
    account: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    nickname: Nickname
    role: Literal["player", "venue_owner"]
    level_id: int | None = None


class UserOut(BaseModel):
    id: int
    account: str
    nickname: str
    role: Literal["player", "venue_owner", "admin"]
    status: Literal["active", "pending", "suspended"]
    level_id: int | None
    credit_score: int


class LoginIn(BaseModel):
    account: str
    password: str


class LoginUser(BaseModel):
    id: int
    nickname: str
    role: Literal["player", "venue_owner", "admin"]


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: LoginUser


class LevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    sort_order: int


class LevelIn(BaseModel):
    name: str = Field(max_length=20)
    description: str | None = Field(default=None, max_length=200)
    sort_order: int


class MeUpdate(BaseModel):
    nickname: Nickname | None = None
    level_id: int | None = None


class PenaltyRecord(BaseModel):
    id: int
    type: Literal["participant_no_show", "host_no_show", "late_cancel", "admin_adjust"]
    points: int  # 分數變動值：扣分為負數，管理員調整可正可負
    reason: str | None  # 只有 admin_adjust 會有值
    invitation_id: int | None
    reservation_id: int | None
    created_at: datetime


class CreditOut(BaseModel):
    credit_score: int
    penalties: list[PenaltyRecord]


class UserStatusIn(BaseModel):
    status: Literal["active", "suspended"]


class CreditAdjustIn(BaseModel):
    delta: int
    reason: str = Field(max_length=200)
