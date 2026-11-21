"""帳號服務（假實作）。真實作由成員 4 完成：密碼雜湊、JWT、停權與審核狀態檢查。"""
from app.deps import CurrentUser
from app.errors import AppError
from app.penalties import service as penalties_service

LEVELS = [
    {"id": 1, "name": "新手", "description": "剛開始接觸羽球", "sort_order": 1},
    {"id": 2, "name": "初階", "description": "能穩定對打", "sort_order": 2},
    {"id": 3, "name": "中階", "description": "具備基本戰術", "sort_order": 3},
    {"id": 4, "name": "中高階", "description": "攻守轉換熟練", "sort_order": 4},
    {"id": 5, "name": "高階", "description": "比賽等級", "sort_order": 5},
]


def _user(user_id: int = 7, **over) -> dict:
    base = {
        "id": user_id,
        "account": "ann",
        "nickname": "Ann",
        "role": "player",
        "status": "active",
        "level_id": 3,
        "credit_score": 100,
    }
    base.update(over)
    return base


def register(data) -> dict:
    status = "pending" if data.role == "venue_owner" else "active"
    return _user(
        7, account=data.account, nickname=data.nickname, role=data.role,
        level_id=data.level_id, status=status,
    )


def login(data) -> dict:
    if data.password == "wrong":
        raise AppError("INVALID_CREDENTIALS")
    return {
        "access_token": "mock-jwt-token",
        "token_type": "bearer",
        "user": {"id": 7, "nickname": "Ann", "role": "player"},
    }


def list_levels() -> list[dict]:
    return LEVELS


def get_me(user: CurrentUser) -> dict:
    return _user(user.id, nickname=user.nickname, role=user.role)


def update_me(user: CurrentUser, data) -> dict:
    changes = data.model_dump(exclude_none=True)
    return _user(user.id, nickname=user.nickname, role=user.role, **changes)


def get_credit(user: CurrentUser) -> dict:
    return {"credit_score": 85, "penalties": penalties_service.list_penalties(user.id)}


def list_users(role=None, status=None, q=None) -> dict:
    items = [_user(7), _user(9, account="bob", nickname="Bob", level_id=2)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def set_user_status(user_id: int, status: str) -> dict:
    return _user(user_id, status=status)


def adjust_credit(user_id: int, delta: int, reason: str) -> dict:
    return _user(user_id, credit_score=100 + delta)


def create_level(data) -> dict:
    if any(l["name"] == data.name or l["sort_order"] == data.sort_order for l in LEVELS):
        raise AppError("LEVEL_EXISTS")
    return {"id": 6, "name": data.name, "description": data.description, "sort_order": data.sort_order}


def update_level(level_id: int, data) -> dict:
    if any(
        l["id"] != level_id and (l["name"] == data.name or l["sort_order"] == data.sort_order)
        for l in LEVELS
    ):
        raise AppError("LEVEL_EXISTS")
    return {"id": level_id, "name": data.name, "description": data.description, "sort_order": data.sort_order}


def delete_level(level_id: int) -> None:
    # 假資料：內建的 1 到 5 級視為仍有使用者或邀約單使用
    if level_id in {l["id"] for l in LEVELS}:
        raise AppError("LEVEL_IN_USE")
