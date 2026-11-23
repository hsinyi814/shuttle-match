"""帳號服務。

已實作：login、get_request_user（feat/auth-jwt）；register、list_levels、get_me、update_me（任務 2）；
管理員端點與 apply_credit_change（任務 7）。get_credit 仍是假資料，屬任務 7b。
"""
from sqlalchemy import delete, func, or_, select, update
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


def apply_credit_change(db: Session, user_id: int, delta: int) -> int:
    """改信譽分數（給 penalties 的 apply_penalty、adjust_credit 呼叫；決議 12）。

    單一 UPDATE，不先讀再寫，同時多筆扣分也不會互相覆蓋；最低到 0。
    不 commit，由呼叫端的交易一起提交。回傳更新後的分數；使用者不存在回 NOT_FOUND。
    """
    new_score = db.scalar(
        update(User)
        .where(User.id == user_id)
        .values(credit_score=func.greatest(0, User.credit_score + delta))
        .returning(User.credit_score)
    )
    if new_score is None:
        raise AppError("NOT_FOUND")
    return new_score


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


# ---- 管理員（UC-14～17；docs/04 4.1、5.7） ----

def list_users(db: Session, role=None, status=None, q=None, page: int = 1, page_size: int = 20) -> dict:
    conds = []
    if role:
        conds.append(User.role == role)
    if status:
        conds.append(User.status == status)
    if q and q.strip():
        # 跳脫 % 和 _，讓使用者輸入的字元照字面比對
        kw = q.strip().replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_")
        pattern = f"%{kw}%"
        conds.append(or_(User.account.ilike(pattern, escape="\\"), User.nickname.ilike(pattern, escape="\\")))
    total = db.scalar(select(func.count()).select_from(User).where(*conds))
    users = db.scalars(
        select(User).where(*conds).order_by(User.id).offset((page - 1) * page_size).limit(page_size)
    )
    return {"items": [_user_out(u) for u in users], "page": page, "page_size": page_size, "total": total}


def set_user_status(db: Session, admin: CurrentUser, user_id: int, status: str) -> dict:
    """審核（pending 改 active）、停權（改 suspended）、解除停權（改 active）。

    審核不通過不呼叫這支，帳號維持 pending（決議 17）。停權在下一次請求就生效（決議 15）。
    管理員不能改自己的狀態，避免把自己停權後沒有管理員能登入。
    """
    if user_id == admin.id:
        raise AppError("FORBIDDEN", "不能變更自己的帳號狀態")
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError("NOT_FOUND")
    user.status = status
    db.commit()
    db.refresh(user)
    return _user_out(user)


def adjust_credit(db: Session, user_id: int, delta: int, reason: str) -> dict:
    """管理員調整信譽：penalties 寫一筆 admin_adjust（points＝delta、存 reason），同一交易改分數（決議 12、13）。"""
    user = _load_user(db, user_id)
    try:
        _penalties().adjust_credit(db, user_id, delta, reason)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(user)
    return _user_out(user)


def _ensure_level_unique(db: Session, name: str, sort_order: int, exclude_id: int | None = None) -> None:
    cond = or_(Level.name == name, Level.sort_order == sort_order)
    if exclude_id is not None:
        cond = cond & (Level.id != exclude_id)
    if db.scalar(select(Level.id).where(cond).limit(1)) is not None:
        raise AppError("LEVEL_EXISTS")


# PostgreSQL 的 SQLSTATE
_UNIQUE_VIOLATION = "23505"
_FK_VIOLATION = "23503"


def _sqlstate(exc: IntegrityError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def _commit_level(db: Session) -> None:
    """唯一約束、外鍵是最後防線：重複 → LEVEL_EXISTS；仍被參照 → LEVEL_IN_USE。"""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        code = {_UNIQUE_VIOLATION: "LEVEL_EXISTS", _FK_VIOLATION: "LEVEL_IN_USE"}.get(_sqlstate(exc))
        if code is None:
            raise
        raise AppError(code) from None


def _lock_level(db: Session, level_id: int) -> Level:
    """鎖住分級這一列（FOR UPDATE）。別的交易要新增參照這個分級的使用者或邀約單時，
    外鍵檢查需要這一列的 KEY SHARE 鎖，會等到這裡提交，所以判斷完到提交之間不會多出新的參照。"""
    level = db.get(Level, level_id, with_for_update=True)
    if level is None:
        raise AppError("NOT_FOUND")
    return level


def _level_referenced(db: Session, level_id: int) -> bool:
    """分級是否被任何資料參照（使用者的 level_id、邀約單的分級範圍）。

    auth 不呼叫其他模組、也不讀別人的表（docs/01 3.1），所以交給資料庫的外鍵判斷：
    在 savepoint 裡試刪這個分級，外鍵擋下代表有人參照；不論結果都回滾，不會真的刪掉。
    呼叫前要先 _lock_level。
    """
    savepoint = db.begin_nested()
    try:
        db.execute(
            delete(Level).where(Level.id == level_id),
            execution_options={"synchronize_session": False},
        )
    except IntegrityError as exc:
        savepoint.rollback()
        if _sqlstate(exc) == _FK_VIOLATION:
            return True
        raise
    savepoint.rollback()
    return False


def create_level(db: Session, data) -> Level:
    _ensure_level_unique(db, data.name, data.sort_order)
    level = Level(name=data.name, description=data.description, sort_order=data.sort_order)
    db.add(level)
    _commit_level(db)
    db.refresh(level)
    return level


def update_level(db: Session, level_id: int, data) -> Level:
    """只改名稱或說明照常允許；改 sort_order 時，被使用者或邀約單使用中回 LEVEL_IN_USE，
    因為邀約單的分級範圍和報名檢查都依 sort_order 比對，改了會讓既有資料的意思跟著變。"""
    level = _lock_level(db, level_id)
    _ensure_level_unique(db, data.name, data.sort_order, exclude_id=level_id)
    if data.sort_order != level.sort_order and _level_referenced(db, level_id):
        raise AppError("LEVEL_IN_USE")
    level.name, level.description, level.sort_order = data.name, data.description, data.sort_order
    _commit_level(db)
    db.refresh(level)
    return level


def delete_level(db: Session, level_id: int) -> None:
    """有使用者或邀約單參照時由外鍵擋下，轉成 LEVEL_IN_USE（auth 不讀別人的表）。"""
    level = _lock_level(db, level_id)
    db.delete(level)
    _commit_level(db)