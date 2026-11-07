"""預約服務（假實作）。真實作由成員 3 完成：交易內 select for update 鎖時段，
並以部分唯一索引作最後防線（docs/03 第 4 章 book／cancel_reservation）。
"""
from app.deps import CurrentUser
from app.errors import AppError
from app.penalties import service as penalties_service
from app.venues import service as venues_service


def _reservation(reservation_id: int = 18, slot: dict | None = None, **over) -> dict:
    slot = slot or venues_service.get_slot(45)
    base = {
        "id": reservation_id,
        "status": "active",
        "pay_status": "unpaid",
        "total_fee": slot["price"],
        "invitation_id": None,
        "slot": {
            "id": slot["id"], "date": slot["date"], "start_time": slot["start_time"],
            "end_time": slot["end_time"], "court_no": slot["court_no"], "venue": slot["venue"],
        },
    }
    base.update(over)
    return base


def get_reservation_summary(reservation_id: int) -> dict:
    """給 invitations.service 呼叫：取得預約資訊。"""
    return _reservation(reservation_id)


def create(user: CurrentUser, slot_id: int) -> dict:
    penalties_service.ensure_can_book(user.id)
    slot = venues_service.get_slot(slot_id)  # 假資料：998 → SLOT_NOT_OPEN、999 → SLOT_TAKEN
    return _reservation(18, slot)


def list_mine(user: CurrentUser) -> dict:
    items = [_reservation(18), _reservation(19, venues_service.get_slot(46), invitation_id=12)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def get(user: CurrentUser, reservation_id: int) -> dict:
    if reservation_id == 999:
        raise AppError("NOT_FOUND")
    return _reservation(reservation_id)


def cancel(user: CurrentUser, reservation_id: int) -> dict:
    if reservation_id == 997:
        raise AppError("RESERVATION_HAS_LOCKED_INVITATION")
    penalties_service.apply_penalty(user.id, "late_cancel", 10, reservation_id=reservation_id)
    return {"id": reservation_id, "status": "cancelled", "late_cancel": True, "penalty_points": 10}


def list_for_owner(venue_id=None, date=None, status=None) -> dict:
    items = [_reservation(18)]
    return {"items": items, "page": 1, "page_size": 20, "total": len(items)}


def set_pay_status(reservation_id: int, pay_status: str) -> dict:
    return _reservation(reservation_id, pay_status=pay_status)


def confirm_attendance(reservation_id: int, result: str) -> dict:
    if result == "no_show":
        penalty = penalties_service.apply_penalty(7, "host_no_show", 20, reservation_id=reservation_id)
        return {"id": reservation_id, "status": "no_show",
                "penalty": {"type": penalty["type"], "points": penalty["points"]}}
    return {"id": reservation_id, "status": "completed", "penalty": None}
