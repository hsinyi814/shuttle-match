"""零打邀約服務（假實作）。真實作由成員 4 完成：發起、報名、退出、結算、出席確認。

每人應付 = ceil(總費用 ÷ 人數)，人數含發起人（BR-07）；這個函式是真的，其餘為假資料。
"""
import math

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.deps import CurrentUser
from app.errors import AppError
from app.invitations.models import Invitation
from app.penalties import service as penalties_service
from app.reservations import service as reservations_service


def per_person_fee(total_fee: int, headcount: int) -> int:
    return math.ceil(total_fee / headcount)


def level_in_use(db: Session, level_id: int) -> bool:
    """是否有邀約單的分級範圍用到這個分級（給 auth 刪除分級時呼叫，auth 不直接讀 invitations 表）。"""
    stmt = select(Invitation.id).where(
        or_(Invitation.min_level_id == level_id, Invitation.max_level_id == level_id)
    ).limit(1)
    return db.scalar(stmt) is not None


def _summary(invitation_id: int = 12, current_count: int = 1, **over) -> dict:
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


def create(user: CurrentUser, data) -> dict:
    reservations_service.get_reservation_summary(data.reservation_id)
    penalties_service.ensure_can_book(user.id)
    if data.min_level_id > data.max_level_id:
        raise AppError("VALIDATION_ERROR", details={"fields": [{"field": "min_level_id", "message": "不可大於 max_level_id"}]})
    if data.reservation_id == 999:
        raise AppError("INVITATION_EXISTS")
    return _summary(12, 1, title=data.title, max_players=data.max_players)


def list_invitations(date=None, level_id=None, lat=None, lng=None) -> dict:
    items = [_summary(12, 3), _summary(13, 5, title="週六早場零打")]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def my_invitations(user: CurrentUser) -> dict:
    items = [_summary(12, 3)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def get_detail(user: CurrentUser, invitation_id: int) -> dict:
    if invitation_id == 999:
        raise AppError("NOT_FOUND")
    return {
        **_summary(invitation_id, 3),
        "participants": [
            {"nickname": "Ann", "level": "中階", "is_host": True},
            {"nickname": "Bob", "level": "初階", "is_host": False},
            {"nickname": "Cat", "level": "中階", "is_host": False},
        ],
        "my_status": "not_joined",
    }


def join(user: CurrentUser, invitation_id: int) -> dict:
    penalties_service.ensure_can_book(user.id)
    # 假資料：999 → 額滿，998 → 已鎖定，997 → 分級不符，996 → 已報名
    fake_errors = {999: "INVITATION_FULL", 998: "INVITATION_CLOSED", 997: "LEVEL_NOT_ALLOWED", 996: "ALREADY_JOINED"}
    if invitation_id in fake_errors:
        raise AppError(fake_errors[invitation_id])
    return {"id": invitation_id, "current_count": 4, "per_person_fee": per_person_fee(1200, 4), "my_status": "joined"}


def leave(user: CurrentUser, invitation_id: int) -> None:
    if invitation_id == 998:
        raise AppError("INVITATION_LOCKED")
    if invitation_id == 997:
        raise AppError("HOST_CANNOT_LEAVE")


def cancel(user: CurrentUser, invitation_id: int) -> dict:
    if invitation_id == 998:
        raise AppError("INVITATION_LOCKED")
    return _summary(invitation_id, 3, status="cancelled")


def confirm_attendance(user: CurrentUser, invitation_id: int, data) -> dict:
    penalties = [
        penalties_service.apply_penalty(m.user_id, "participant_no_show", 10, invitation_id=invitation_id)
        for m in data.marks
        if m.result == "no_show"
    ]
    return {"status": "completed", "penalties": penalties}


def set_participant_pay_status(user: CurrentUser, invitation_id: int, user_id: int, pay_status: str) -> dict:
    return {"invitation_id": invitation_id, "user_id": user_id, "pay_status": pay_status}


def settle(invitation_id: int) -> dict:
    return {
        "id": invitation_id,
        "status": "locked",
        "locked_headcount": 3,
        "locked_at": "2026-11-20T17:00:00+08:00",
        "per_person_fee": per_person_fee(1200, 3),
    }
