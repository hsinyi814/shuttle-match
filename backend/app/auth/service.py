"""帳號服務。

已實作：login、get_request_user（feat/auth-jwt）；register、list_levels、get_me、update_me（任務 2）。
其餘仍是假資料：admin 屬任務 7；credit 屬任務 7b。
"""
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Level, User
from app.auth.security import DUMMY_HASH, create_access_token, hash_password, verify_password
from app.config import settings
from app.deps import CurrentUser
from app.errors import AppError

def _penalties():
    """penalties.service。auth 與 penalties 互相呼叫（ADR-08），auth 這邊一律在函式內 import，
    檔案最上方不 import，不論哪個模組先被載入都不會循環匯入出錯。"""
    from app.penalties import service as penalties_service

    return penalties_service


# 帳號狀態 -> 錯誤碼（docs/04 第 1、2 章；PR #12 決議 #14、#15）
_BLOCKED_STATUS = {"pending": "ACCOUNT_PENDING", "suspended": "ACCOUNT_SUSPENDED"}


def _ensure_not_blocked(user: User) -> None:
    code = _BLOCKED_STATUS.get(user.status)
    if code:
        raise AppError(code)


def login(db: Session, data) -> dict:
    """先驗密碼，密碼正確才檢查帳號狀態，避免密碼錯時透露帳號是否待審或停權。"""
    user = db.scalar(select(User).where(User.account == data.account))
    if user is None:
        verify_password(data.password, DUMMY_HASH)
        raise AppError("INVALID_CREDENTIALS")
    if not verify_password(data.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS")
    _ensure_not_blocked(user)
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {"id": user.id, "nickname": user.nickname, "role": user.role},
    }


def get_request_user(db: Session, user_id: int) -> CurrentUser:
    """每次請求重讀使用者（決議 #15）：停權、改角色立即生效，不必等 token 過期。"""
    user = db.get(User, user_id)
    if user is None:
        raise AppError("AUTH_REQUIRED")
    _ensure_not_blocked(user)
    return CurrentUser(id=user.id, nickname=user.nickname, role=user.role)  # type: ignore[arg-type]


# ---- 給其他模組呼叫的介面 ------------------------------------------------------
# hash_password 由上方從 security import，seed 用 auth_service.hash_password 取得（決議 24）。


def get_level(db: Session, level_id: int) -> dict | None:
    """分級的 id、名稱與排序；不存在回 None。給 invitations 用（不直接讀 levels）。"""
    level = db.get(Level, level_id)
    if level is None:
        return None
    return {"id": level.id, "name": level.name, "sort_order": level.sort_order}


def get_user_brief(db: Session, user_id: int) -> dict | None:
    """使用者的暱稱與分級（只給其他模組顯示與比對用，不含帳號，NFR-06）；不存在回 None。"""
    user = db.get(User, user_id)
    if user is None:
        return None
    return {"id": user.id, "nickname": user.nickname, "level_id": user.level_id}


def get_credit_score(db: Session, user_id: int) -> int:
    """目前信譽分數，給 penalties.ensure_can_book 用（決議 22）。使用者不存在丟 NOT_FOUND。不鎖、不 commit。"""
    credit = db.scalar(select(User.credit_score).where(User.id == user_id))
    if credit is None:
        raise AppError("NOT_FOUND")
    return credit


def _user_out(user: User) -> dict:
    """使用者物件（docs/04 5.1 的註冊回應格式），不含 password_hash。"""
    return {
        "id": user.id,
        "account": user.account,
        "nickname": user.nickname,
        "role": user.role,
        "status": user.status,
        "level_id": user.level_id,
        "credit_score": user.credit_score,
    }


def _ensure_level_exists(db: Session, level_id: int | None) -> None:
    if level_id is not None and db.get(Level, level_id) is None:
        raise AppError(
            "VALIDATION_ERROR",
            details={"fields": [{"field": "level_id", "message": "分級不存在"}]},
        )


def _account_taken(db: Session, account: str) -> bool:
    return db.scalar(select(User.id).where(User.account == account)) is not None


def register(db: Session, data) -> dict:
    """註冊：球場方為 pending，等管理員審核（BR-13）；球友為 active。"""
    if _account_taken(db, data.account):
        raise AppError("ACCOUNT_EXISTS")
    _ensure_level_exists(db, data.level_id)
    user = User(
        account=data.account,
        password_hash=hash_password(data.password),
        nickname=data.nickname,
        role=data.role,
        level_id=data.level_id,
        credit_score=settings.credit_initial,
        status="pending" if data.role == "venue_owner" else "active",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # 兩個請求同時註冊同一帳號：先查過也可能都沒查到，由唯一約束擋下後到的
        db.rollback()
        raise AppError("ACCOUNT_EXISTS") from None
    db.refresh(user)
    return _user_out(user)


def list_levels(db: Session) -> list[Level]:
    return list(db.scalars(select(Level).order_by(Level.sort_order)))


def _load_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise AppError("NOT_FOUND")
    return user


def get_me(db: Session, user: CurrentUser) -> dict:
    return _user_out(_load_user(db, user.id))


def update_me(db: Session, user: CurrentUser, data) -> dict:
    """只更新有帶值的欄位；帶 null 視為不修改。"""
    changes = data.model_dump(exclude_none=True)
    if "level_id" in changes:
        _ensure_level_exists(db, changes["level_id"])
    me = _load_user(db, user.id)
    for field, value in changes.items():
        setattr(me, field, value)
    db.commit()
    db.refresh(me)
    return _user_out(me)


# ---- 以下仍是假資料：admin 屬任務 7（roadmap 9）；credit 屬任務 7b ----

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


_FAKE_LEVELS = [
    {"id": 1, "name": "新手", "sort_order": 1},
    {"id": 2, "name": "初階", "sort_order": 2},
    {"id": 3, "name": "中階", "sort_order": 3},
    {"id": 4, "name": "中高階", "sort_order": 4},
    {"id": 5, "name": "高階", "sort_order": 5},
]


def get_credit(user: CurrentUser) -> dict:
    # 假資料（docs/04 5.8）；真實作改呼叫 penalties_service.list_penalties(db, user.id)
    return {
        "credit_score": 85,
        "penalties": [
            {"id": 1, "type": "late_cancel", "points": -10, "reason": None, "invitation_id": None,
             "reservation_id": 18, "created_at": "2026-11-19T10:00:00+08:00"},
            {"id": 2, "type": "admin_adjust", "points": 5, "reason": "申訴成功", "invitation_id": None,
             "reservation_id": None, "created_at": "2026-11-21T09:00:00+08:00"},
        ],
    }


def list_users(role=None, status=None, q=None) -> dict:
    items = [_user(7), _user(9, account="bob", nickname="Bob", level_id=2)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def set_user_status(user_id: int, status: str) -> dict:
    return _user(user_id, status=status)


def adjust_credit(user_id: int, delta: int, reason: str) -> dict:
    return _user(user_id, credit_score=100 + delta)


def create_level(data) -> dict:
    if any(l["name"] == data.name or l["sort_order"] == data.sort_order for l in _FAKE_LEVELS):
        raise AppError("LEVEL_EXISTS")
    return {"id": 6, "name": data.name, "description": data.description, "sort_order": data.sort_order}


def update_level(level_id: int, data) -> dict:
    if any(
        l["id"] != level_id and (l["name"] == data.name or l["sort_order"] == data.sort_order)
        for l in _FAKE_LEVELS
    ):
        raise AppError("LEVEL_EXISTS")
    return {"id": level_id, "name": data.name, "description": data.description, "sort_order": data.sort_order}


def delete_level(level_id: int) -> None:
    # 假資料：內建的 1 到 5 級視為仍有使用者或邀約單使用
    if level_id in {l["id"] for l in _FAKE_LEVELS}:
        raise AppError("LEVEL_IN_USE")


# ---- 給 penalties 呼叫的信譽介面 --------------------------------------------
# apply_credit_change 先用成員 3 在 PR #42 暫放的版本（main 上的 penalties 已經會呼叫它）；
# 成員 4 的版本在 feat/auth-admin（PR #22），合併時以 #22 為準（決議 22）。
# get_credit_score 在上方「給其他模組呼叫的介面」（決議 22），這裡不重複定義。


def apply_credit_change(db: Session, user_id: int, delta: int) -> int:
    """以單一 UPDATE 改信譽：credit_score = GREATEST(0, credit_score + delta)，回傳新分數。

    不先讀再寫，同時扣分也不會互相蓋掉；不 commit；使用者不存在丟 NOT_FOUND。
    """
    new_score = db.execute(
        update(User)
        .where(User.id == user_id)
        .values(credit_score=func.greatest(0, User.credit_score + delta))
        .returning(User.credit_score)
        .execution_options(synchronize_session=False)
    ).scalar_one_or_none()
    if new_score is None:
        raise AppError("NOT_FOUND")
    return new_score