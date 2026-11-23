"""信譽扣分與門檻檢查（docs/03 第 4 章；BR-11）。

和成員 4 約定的介面（全部不 commit，由呼叫端的交易決定提交或回滾）：
- ensure_can_book(db, user_id)：信譽低於門檻丟 CREDIT_TOO_LOW
- apply_penalty(db, user_id, type_, points, *, invitation_id=None, reservation_id=None)
  points 傳「正數的扣分值」（設定檔的 PENALTY_*），寫入時存成負數；
  INSERT ... ON CONFLICT DO NOTHING，只有真的插入才扣分，同一事件只扣一次
- adjust_credit(db, user_id, delta, reason)：管理員調整，不受唯一索引限制
- list_penalties(db, user_id)：給 GET /me/credit，由舊到新

分數一律透過 auth.service.apply_credit_change 修改，penalties 不直接寫 users 表。
auth.service 也 import 這個模組，所以這裡用 `from app.auth import service as auth_service`，
而且只在函式裡取用它的屬性，避免載入時互相引用出錯。
"""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.config import settings
from app.errors import AppError
from app.penalties.models import Penalty
from app.timeutil import TZ

# apply_penalty 可用的類型與必須帶的參照
_EVENT_REF = {
    "participant_no_show": "invitation_id",
    "host_no_show": "reservation_id",
    "late_cancel": "reservation_id",
}


def ensure_can_book(db: Session, user_id: int) -> None:
    """信譽低於門檻不可預約與報名（BR-11）。不需要鎖。

    帳號狀態（停權、待審核）由 get_current_user 在每次請求時檢查，這裡只看信譽。
    """
    credit = auth_service.get_credit_score(db, user_id)
    if credit < settings.credit_min_to_book:
        raise AppError("CREDIT_TOO_LOW")


def apply_penalty(
    db: Session,
    user_id: int,
    type_: str,
    points: int,
    *,
    invitation_id: int | None = None,
    reservation_id: int | None = None,
) -> dict | None:
    """扣分。回傳 {user_id, type, points}（points 為正數，表示扣了幾分）；
    同一事件已經扣過時回傳 None，信譽不變。不 commit。
    """
    ref = _EVENT_REF.get(type_)
    if ref is None:
        raise ValueError(f"apply_penalty 不支援的類型：{type_}（管理員調整請用 adjust_credit）")
    if points <= 0:
        raise ValueError("points 請傳正數的扣分值，例如 settings.penalty_host")
    if {"invitation_id": invitation_id, "reservation_id": reservation_id}[ref] is None:
        raise ValueError(f"{type_} 必須帶 {ref}")

    table = Penalty.__table__
    inserted_id = db.execute(
        insert(table)
        .values(
            user_id=user_id,
            type=type_,
            points=-points,
            invitation_id=invitation_id,
            reservation_id=reservation_id,
        )
        .on_conflict_do_nothing()
        .returning(table.c.id)
    ).scalar_one_or_none()
    if inserted_id is None:
        return None

    auth_service.apply_credit_change(db, user_id, -points)
    return {"user_id": user_id, "type": type_, "points": points}


def adjust_credit(db: Session, user_id: int, delta: int, reason: str) -> None:
    """管理員調整信譽（UC-15）：新增 admin_adjust 紀錄，points 存 delta 原值。不 commit。

    先改分數再寫紀錄：使用者不存在時 apply_credit_change 會丟 NOT_FOUND，
    不會變成外鍵錯誤。delta 與 reason 的格式由 auth 的 schema 檢查。
    """
    auth_service.apply_credit_change(db, user_id, delta)
    db.add(Penalty(user_id=user_id, type="admin_adjust", points=delta, reason=reason))
    db.flush()


def list_penalties(db: Session, user_id: int) -> list[dict]:
    """該使用者的扣分與調整紀錄，由舊到新（docs/04 5.8 的範例與前端 mock；決議 23）。

    created_at 相同時依 id 排序。points 是變動值，扣分為負數。
    """
    rows = db.scalars(
        select(Penalty).where(Penalty.user_id == user_id).order_by(Penalty.created_at, Penalty.id)
    ).all()
    return [
        {
            "id": p.id,
            "type": p.type,
            "points": p.points,
            "reason": p.reason,
            "invitation_id": p.invitation_id,
            "reservation_id": p.reservation_id,
            "created_at": p.created_at.astimezone(TZ),
        }
        for p in rows
    ]
