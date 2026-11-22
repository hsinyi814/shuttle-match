"""零打邀約服務。

已實作：發起 create、報名 join；給 reservations 的 cancel_for_reservation、invitation_id_for_reservation（任務 3）；
退出 leave、取消 cancel（任務 4）；結算 settle_due、settle（任務 5）。仍是假資料：列表與詳情（任務 3b）、出席確認（任務 6）。

模組依賴（docs/01 3.1、docs/03 ADR-07）：
- reservations 和 invitations 互相呼叫，所以 reservations 一律在函式內 import（見 _reservations()），
  不放在檔案最上方，避免循環匯入。
- 不讀其他模組的表：預約與時段資訊找 reservations，使用者與分級找 auth，信譽門檻找 penalties。
"""
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.config import settings
from app.deps import CurrentUser
from app.errors import AppError
from app.invitations.models import Invitation, Participation
from app.penalties import service as penalties_service


def _reservations():
    """reservations.service；在函式內 import，避免和 reservations 互相 import 造成循環（ADR-07）。"""
    from app.reservations import service as reservations_service

    return reservations_service


def per_person_fee(total_fee: int, headcount: int) -> int:
    return math.ceil(total_fee / headcount)


def _local(dt: datetime) -> datetime:
    """回應的時間一律轉成 Asia/Taipei（docs/04 第 1 章範例帶 +08:00）。"""
    return dt.astimezone(ZoneInfo(settings.timezone))


def is_open(inv: Invitation, now: datetime) -> bool:
    """「開放」＝status 是 open 且還沒到 settle_at；排程還沒跑時，過了 settle_at 也視同鎖定（決議 2）。"""
    return inv.status == "open" and now < inv.settle_at


def _count(db: Session, invitation_id: int) -> int:
    stmt = select(func.count()).select_from(Participation).where(Participation.invitation_id == invitation_id)
    return db.scalar(stmt)


def _headcount(inv: Invitation, count: int) -> int:
    """算每人金額用的人數：鎖定或完成後用 locked_headcount（docs/03 per_person_fee）。"""
    if inv.status in ("locked", "completed") and inv.locked_headcount:
        return inv.locked_headcount
    return count


def _validation_error(field: str, message: str) -> AppError:
    return AppError("VALIDATION_ERROR", details={"fields": [{"field": field, "message": message}]})


def _summary(db: Session, inv: Invitation, res: dict | None = None) -> dict:
    """邀約摘要物件（docs/04 5.4）。"""
    res = res or _reservations().get_reservation_summary(db, inv.reservation_id)
    count = _count(db, inv.id)
    lo = auth_service.get_level(db, inv.min_level_id)
    hi = auth_service.get_level(db, inv.max_level_id)
    host = auth_service.get_user_brief(db, res["user_id"])
    return {
        "id": inv.id,
        "title": inv.title,
        "status": inv.status,
        "venue": res["venue"],
        "court_no": res["court_no"],
        "slot": res["slot"],
        "max_players": inv.max_players,
        "current_count": count,
        "min_level": {"id": lo["id"], "name": lo["name"]},
        "max_level": {"id": hi["id"], "name": hi["name"]},
        "settle_at": _local(inv.settle_at),
        "total_fee": res["total_fee"],
        "per_person_fee": per_person_fee(res["total_fee"], _headcount(inv, count)),
        "host": {"nickname": host["nickname"] if host else ""},
    }


# ---- 發起（UC-06；docs/03 create_invitation；docs/04 5.4） ----

def _invitation_exists(db: Session, reservation_id: int) -> bool:
    return db.scalar(select(Invitation.id).where(Invitation.reservation_id == reservation_id)) is not None


def create(db: Session, user: CurrentUser, data, now: datetime) -> dict:
    # 鎖住預約：不存在 NOT_FOUND、不是本人 FORBIDDEN、不是 active RESERVATION_NOT_ACTIVE（由 reservations 判斷）
    res = _reservations().lock_active_for_host(db, user.id, data.reservation_id)
    # 已取消的邀約單也算，同一筆預約不能再發起（決議 7）
    if _invitation_exists(db, data.reservation_id):
        raise AppError("INVITATION_EXISTS")
    settle_at = res["slot_start"] - timedelta(hours=settings.settle_hours)
    if now >= settle_at:
        raise AppError("INVITATION_TOO_LATE")
    lo = auth_service.get_level(db, data.min_level_id)
    if lo is None:
        raise _validation_error("min_level_id", "分級不存在")
    hi = auth_service.get_level(db, data.max_level_id)
    if hi is None:
        raise _validation_error("max_level_id", "分級不存在")
    if lo["sort_order"] > hi["sort_order"]:
        raise _validation_error("min_level_id", "分級下限不可高於上限")

    inv = Invitation(
        reservation_id=data.reservation_id,
        title=data.title,
        max_players=data.max_players,
        min_level_id=data.min_level_id,
        max_level_id=data.max_level_id,
        settle_at=settle_at,
        status="open",
    )
    db.add(inv)
    try:
        db.flush()
    except IntegrityError:
        # reservation_id 的唯一約束是最後防線
        db.rollback()
        raise AppError("INVITATION_EXISTS") from None
    db.add(Participation(invitation_id=inv.id, user_id=user.id))  # 發起人也有一筆參加紀錄（BR-03）
    db.commit()
    db.refresh(inv)
    return _summary(db, inv)


# ---- 報名（UC-07；docs/03 join；docs/04 5.5；決議 1、2、5） ----

def _lock(db: Session, invitation_id: int) -> Invitation:
    inv = db.get(Invitation, invitation_id, with_for_update=True)
    if inv is None:
        raise AppError("NOT_FOUND")
    return inv


def _has_joined(db: Session, invitation_id: int, user_id: int) -> bool:
    stmt = select(Participation.id).where(
        Participation.invitation_id == invitation_id, Participation.user_id == user_id
    )
    return db.scalar(stmt) is not None


def _level_allowed(db: Session, inv: Invitation, level_id: int | None) -> bool:
    """未自評不行；比的是 sort_order，不是 id（決議 5）。"""
    if level_id is None:
        return False
    mine = auth_service.get_level(db, level_id)
    lo = auth_service.get_level(db, inv.min_level_id)
    hi = auth_service.get_level(db, inv.max_level_id)
    return lo["sort_order"] <= mine["sort_order"] <= hi["sort_order"]


def join(db: Session, user: CurrentUser, invitation_id: int, now: datetime) -> dict:
    """檢查順序（決議 1）：信譽 → 鎖單 → 開放 → 已報名 → 額滿 → 分級；唯一約束是最後防線。"""
    penalties_service.ensure_can_book(db, user.id)  # CREDIT_TOO_LOW，不需要鎖
    inv = _lock(db, invitation_id)  # 同一張單的報名排隊進行，人數不會超過上限（NFR-03）
    if not is_open(inv, now):
        raise AppError("INVITATION_CLOSED")
    if _has_joined(db, inv.id, user.id):
        raise AppError("ALREADY_JOINED")  # 發起人也算已報名
    count = _count(db, inv.id)
    if count >= inv.max_players:
        raise AppError("INVITATION_FULL")
    me = auth_service.get_user_brief(db, user.id)
    if not _level_allowed(db, inv, me["level_id"] if me else None):
        raise AppError("LEVEL_NOT_ALLOWED")

    db.add(Participation(invitation_id=inv.id, user_id=user.id))
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError("ALREADY_JOINED") from None
    count += 1
    return {
        "id": inv.id,
        "current_count": count,
        "per_person_fee": per_person_fee(res["total_fee"], count),
        "my_status": "joined",
    }


# ---- 退出與取消（UC-07；docs/03 leave、cancel；docs/04 5.5；決議 2） ----

def leave(db: Session, user: CurrentUser, invitation_id: int, now: datetime) -> None:
    """鎖單 → 不開放（含已過 settle_at）INVITATION_LOCKED → 發起人 HOST_CANNOT_LEAVE → 刪除參加紀錄。
    沒報名的人退出不做事（和前端 mock 一致，重送也安全）。"""
    inv = _lock(db, invitation_id)
    if not is_open(inv, now):
        raise AppError("INVITATION_LOCKED")
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    if res["user_id"] == user.id:
        raise AppError("HOST_CANNOT_LEAVE")
    db.execute(
        delete(Participation).where(
            Participation.invitation_id == inv.id, Participation.user_id == user.id
        )
    )
    db.commit()


def cancel(db: Session, user: CurrentUser, invitation_id: int, now: datetime) -> dict:
    """鎖單 → 不是預約者本人 FORBIDDEN → 不開放（含已過 settle_at）INVITATION_LOCKED → 改 cancelled。
    預約保留在發起人名下；參加紀錄保留。"""
    inv = _lock(db, invitation_id)
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    if res["user_id"] != user.id:
        raise AppError("FORBIDDEN")
    if not is_open(inv, now):
        raise AppError("INVITATION_LOCKED")
    inv.status = "cancelled"
    db.commit()
    db.refresh(inv)
    return _summary(db, inv, res)


# ---- 結算（UC-13；docs/03 settle_due；決議 8；ADR-04） ----

def _lock_invitation(db: Session, inv: Invitation, now: datetime) -> None:
    """把一張 open 的單鎖定：寫入鎖定人數與時間。呼叫前要先鎖住這一列。"""
    inv.locked_headcount = _count(db, inv.id)
    inv.locked_at = now
    inv.status = "locked"


def settle_due(db: Session, now: datetime) -> int:
    """給成員 3 的排程每分鐘呼叫：鎖定所有 status 是 open 且 settle_at <= now 的單，自己 commit，回傳鎖定幾張。

    用 FOR UPDATE SKIP LOCKED：同時有兩個排程在跑，或某張單正有人在報名，被鎖住的列這次跳過、
    下一輪再處理；已鎖定的單不是 open，不會被再處理一次，所以重複執行不會重複鎖定（NFR-04）。
    """
    stmt = (
        select(Invitation)
        .where(Invitation.status == "open", Invitation.settle_at <= now)
        .order_by(Invitation.id)
        .with_for_update(skip_locked=True)
    )
    invitations = list(db.scalars(stmt))
    for inv in invitations:
        _lock_invitation(db, inv, now)
    db.commit()
    return len(invitations)


def settle(db: Session, invitation_id: int, now: datetime) -> dict:
    """手動結算，供展示與測試（決議 8）：不檢查 settle_at，open 直接鎖定；
    已 locked 回傳目前狀態（重複呼叫沒有作用）；cancelled 或 completed 回 INVITATION_CLOSED。"""
    inv = _lock(db, invitation_id)
    if inv.status in ("cancelled", "completed"):
        raise AppError("INVITATION_CLOSED")
    if inv.status == "open":
        _lock_invitation(db, inv, now)
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    db.commit()
    db.refresh(inv)
    return {
        "id": inv.id,
        "status": inv.status,
        "locked_headcount": inv.locked_headcount,
        "locked_at": _local(inv.locked_at),
        "per_person_fee": per_person_fee(res["total_fee"], inv.locked_headcount),
    }


# ---- 給 reservations 呼叫（docs/03 cancel_reservation、cancel_for_reservation；決議 2、3、7） ----

def cancel_for_reservation(db: Session, reservation_id: int, now: datetime) -> None:
    """取消預約時，由 reservations 在同一個交易內呼叫；不 commit。

    沒有邀約單或已取消：不做事。locked、completed 或已過 settle_at：RESERVATION_HAS_LOCKED_INVITATION。
    其餘（開放中）：邀約單改成 cancelled。
    """
    stmt = select(Invitation).where(Invitation.reservation_id == reservation_id).with_for_update()
    inv = db.scalar(stmt)
    if inv is None or inv.status == "cancelled":
        return
    if not is_open(inv, now):
        raise AppError("RESERVATION_HAS_LOCKED_INVITATION")
    inv.status = "cancelled"
    db.flush()


def invitation_id_for_reservation(db: Session, reservation_id: int) -> int | None:
    """這筆預約的邀約單 id（含已取消的，決議 7）；沒有回 None。給預約回應的 invitation_id 用。"""
    return db.scalar(select(Invitation.id).where(Invitation.reservation_id == reservation_id))


# ---- 以下仍是假資料 ----

def _fake_summary(invitation_id: int = 12, current_count: int = 1, **over) -> dict:
    base = {
        "id": invitation_id,
        "title": "週五晚間零打",
        "status": "open",
        "venue": {"id": 3, "name": "示範羽球館"},
        "court_no": "A1",
        "slot": {"date": "2026-11-20", "start_time": "19:00", "end_time": "21:00"},
        "max_players": 8,
        "current_count": current_count,
        "min_level": {"id": 2, "name": "初階"},
        "max_level": {"id": 4, "name": "中高階"},
        "settle_at": "2026-11-20T17:00:00+08:00",
        "total_fee": 1200,
        "per_person_fee": per_person_fee(1200, current_count),
        "host": {"nickname": "Ann"},
    }
    base.update(over)
    return base


def list_invitations(date=None, level_id=None, lat=None, lng=None) -> dict:
    items = [_fake_summary(12, 3), _fake_summary(13, 5, title="週六早場零打")]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def my_invitations(user: CurrentUser) -> dict:
    items = [_fake_summary(12, 3)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def get_detail(user: CurrentUser, invitation_id: int) -> dict:
    if invitation_id == 999:
        raise AppError("NOT_FOUND")
    return {
        **_fake_summary(invitation_id, 3),
        "participants": [
            {"nickname": "Ann", "level": "中階", "is_host": True},
            {"nickname": "Bob", "level": "初階", "is_host": False},
            {"nickname": "Cat", "level": "中階", "is_host": False},
        ],
        "my_status": "not_joined",
    }


def confirm_attendance(user: CurrentUser, invitation_id: int, data) -> dict:
    penalties = [
        penalties_service.apply_penalty(m.user_id, "participant_no_show", 10, invitation_id=invitation_id)
        for m in data.marks
        if m.result == "no_show"
    ]
    return {"status": "completed", "penalties": penalties}


def set_participant_pay_status(user: CurrentUser, invitation_id: int, user_id: int, pay_status: str) -> dict:
    return {"invitation_id": invitation_id, "user_id": user_id, "pay_status": pay_status}
