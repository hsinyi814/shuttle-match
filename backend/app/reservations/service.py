"""預約（UC-04、05、08、12；docs/03 第 4 章；docs/04 4.3）。

會呼叫：venues（時段）、penalties（信譽門檻、扣分）、invitations（取消預約時連動邀約單）。
invitations 也會呼叫這裡，所以 invitations.service 一律在函式內 import（ADR-07）。

給成員 4 的 invitations 呼叫：
- lock_active_for_host(db, host_id, reservation_id) -> dict：鎖住預約，不 commit
- get_reservation_summary(db, reservation_id) -> dict：不鎖
兩者回傳格式相同：id、user_id、status、total_fee、slot_start（帶時區）、
slot {date（date 物件）、start_time、end_time（"19:00"）}、court_no、venue {id, name}
"""
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import transaction
from app.deps import CurrentUser
from app.errors import AppError
from app.penalties import service as penalties_service
from app.reservations.models import Reservation
from app.timeutil import now_taipei
from app.venues import service as venues_service


# ---------- 與 invitations 的介面（函式內 import，避免循環引用） ----------


def _invitation_id(db: Session, reservation_id: int) -> int | None:
    """這筆預約的邀約單 id（含已取消的，決議 7）；沒有回 None。"""
    from app.invitations import service as invitations_service

    return invitations_service.invitation_id_for_reservation(db, reservation_id)


def _cancel_invitation(db: Session, reservation_id: int, now: datetime) -> None:
    """同一交易內連動取消邀約單；已鎖定、完成或已過 settle_at 時丟 RESERVATION_HAS_LOCKED_INVITATION。"""
    from app.invitations import service as invitations_service

    invitations_service.cancel_for_reservation(db, reservation_id, now)


# ---------- 內部輔助 ----------


def _lock(db: Session, reservation_id: int) -> Reservation:
    reservation = db.scalars(
        select(Reservation)
        .where(Reservation.id == reservation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if reservation is None:
        raise AppError("NOT_FOUND")
    return reservation


def _get(db: Session, reservation_id: int) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise AppError("NOT_FOUND")
    return reservation


def _slot_info(db: Session, reservation: Reservation) -> dict:
    return venues_service.get_slot_infos(db, [reservation.slot_id])[reservation.slot_id]


def _out(db: Session, reservations: list[Reservation]) -> list[dict]:
    """轉成 docs/04 5.3 的格式。"""
    infos = venues_service.get_slot_infos(db, [r.slot_id for r in reservations])
    result = []
    for r in reservations:
        info = infos[r.slot_id]
        result.append({
            "id": r.id,
            "status": r.status,
            "pay_status": r.pay_status,
            "total_fee": r.total_fee,
            "invitation_id": _invitation_id(db, r.id),
            "slot": {
                "id": info["id"], "date": info["date"], "start_time": info["start_time"],
                "end_time": info["end_time"], "court_no": info["court_no"], "venue": info["venue"],
            },
        })
    return result


def _summary(db: Session, reservation: Reservation, info: dict | None = None) -> dict:
    if info is None:
        info = _slot_info(db, reservation)
    return {
        "id": reservation.id,
        "user_id": reservation.user_id,
        "status": reservation.status,
        "total_fee": reservation.total_fee,
        "slot_start": info["slot_start"],
        "slot": {"date": info["date"], "start_time": info["start_time"], "end_time": info["end_time"]},
        "court_no": info["court_no"],
        "venue": info["venue"],
    }


def _page(items: list, page: int, page_size: int, total: int) -> dict:
    return {"items": items, "page": page, "page_size": page_size, "total": total}


# ---------- 球友 ----------


def create(db: Session, user: CurrentUser, slot_id: int, now: datetime | None = None) -> dict:
    """預約時段（BR-01、02、11）：鎖時段 → 確認可預約 → 記下當下價格 → 時段改為 booked。

    兩人同時預約時，FOR UPDATE 讓後到者等待，輪到它時讀到的是 booked；
    部分唯一索引 uq_reservation_slot_live 是最後防線。
    """
    penalties_service.ensure_can_book(db, user.id)
    now = now or now_taipei()
    with transaction(db):
        slot = venues_service.lock_slot(db, slot_id)
        if slot["status"] == "booked":
            raise AppError("SLOT_TAKEN")
        if slot["status"] != "open" or slot["slot_start"] <= now:
            raise AppError("SLOT_NOT_OPEN")
        reservation = Reservation(user_id=user.id, slot_id=slot_id, total_fee=slot["price"])
        db.add(reservation)
        try:
            db.flush()
        except IntegrityError as exc:
            raise AppError("SLOT_TAKEN") from exc
        venues_service.mark_booked(db, slot_id)
    return _out(db, [reservation])[0]


def list_mine(db: Session, user: CurrentUser, page: int = 1, page_size: int = 20) -> dict:
    base = select(Reservation).where(Reservation.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(Reservation.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return _page(_out(db, list(rows)), page, page_size, total)


def get(db: Session, user: CurrentUser, reservation_id: int) -> dict:
    """預約詳情：限預約者或該球場的球場方。"""
    reservation = _get(db, reservation_id)
    if reservation.user_id != user.id and _slot_info(db, reservation)["owner_id"] != user.id:
        raise AppError("FORBIDDEN")
    return _out(db, [reservation])[0]


def cancel(db: Session, user: CurrentUser, reservation_id: int, now: datetime | None = None) -> dict:
    """取消預約（UC-05、BR-12），整個流程在同一個交易內。

    邀約單已鎖定、已完成或已過結算時間時，invitations 會丟 RESERVATION_HAS_LOCKED_INVITATION，
    整筆回滾，預約與時段都維持原狀。
    """
    now = now or now_taipei()
    with transaction(db):
        reservation = _lock(db, reservation_id)
        if reservation.user_id != user.id:
            raise AppError("FORBIDDEN")
        if reservation.status != "active":
            raise AppError("RESERVATION_NOT_ACTIVE")
        start = _slot_info(db, reservation)["slot_start"]
        if now >= start:
            raise AppError("RESERVATION_NOT_ACTIVE", "已過開打時間，不可取消預約")

        _cancel_invitation(db, reservation.id, now)
        reservation.status = "cancelled"
        reservation.cancelled_at = now
        venues_service.release_slot(db, reservation.slot_id)

        late_cancel = now > start - timedelta(hours=settings.cancel_deadline_hours)
        penalty_points = 0
        if late_cancel:
            applied = penalties_service.apply_penalty(
                db, user.id, "late_cancel", settings.penalty_late_cancel, reservation_id=reservation.id
            )
            penalty_points = applied["points"] if applied else 0
    return {"id": reservation.id, "status": "cancelled", "late_cancel": late_cancel, "penalty_points": penalty_points}


# ---------- 球場方 ----------


def list_for_owner(
    db: Session,
    user: CurrentUser,
    venue_id: int | None = None,
    day: date | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """球場方自家球場的預約，依時段的日期與開始時間排序。

    指定 venue_id 時，球場不存在回 NOT_FOUND，不是該球場的球場方回 FORBIDDEN（PROGRESS 任務 6）。
    """
    if venue_id is not None:
        venues_service.ensure_venue_owner(db, user, venue_id)
    slot_ids = venues_service.owner_slot_ids(db, user.id, venue_id, day)
    if not slot_ids:
        return _page([], page, page_size, 0)
    stmt = select(Reservation).where(Reservation.slot_id.in_(slot_ids))
    if status is not None:
        stmt = stmt.where(Reservation.status == status)
    order = {slot_id: i for i, slot_id in enumerate(slot_ids)}
    rows = sorted(db.scalars(stmt).all(), key=lambda r: (order[r.slot_id], r.id))
    start = (page - 1) * page_size
    return _page(_out(db, rows[start: start + page_size]), page, page_size, len(rows))


def set_pay_status(db: Session, user: CurrentUser, reservation_id: int, pay_status: str) -> dict:
    """系統不處理金流，只記錄付款狀態；限該球場的球場方。"""
    with transaction(db):
        reservation = _lock(db, reservation_id)
        if _slot_info(db, reservation)["owner_id"] != user.id:
            raise AppError("FORBIDDEN")
        reservation.pay_status = pay_status
    return _out(db, [reservation])[0]


def confirm_attendance(
    db: Session, user: CurrentUser, reservation_id: int, result: str, now: datetime | None = None
) -> dict:
    """球場方確認預約者本人到場（UC-08）：到場 completed；未到 no_show 並扣分。重複確認不重複扣分。"""
    now = now or now_taipei()
    with transaction(db):
        reservation = _lock(db, reservation_id)
        info = _slot_info(db, reservation)
        if info["owner_id"] != user.id:
            raise AppError("FORBIDDEN")
        if reservation.status in ("completed", "no_show"):
            raise AppError("ALREADY_CONFIRMED")
        if reservation.status != "active":
            raise AppError("RESERVATION_NOT_ACTIVE")
        if now < info["slot_start"]:
            raise AppError("ATTENDANCE_NOT_ALLOWED_YET")

        penalty = None
        if result == "attended":
            reservation.status = "completed"
        else:
            reservation.status = "no_show"
            applied = penalties_service.apply_penalty(
                db, reservation.user_id, "host_no_show", settings.penalty_host, reservation_id=reservation.id
            )
            if applied:
                penalty = {"type": applied["type"], "points": applied["points"]}
    return {"id": reservation.id, "status": reservation.status, "penalty": penalty}


# ---------- 給 invitations 呼叫 ----------


def lock_active_for_host(db: Session, host_id: int, reservation_id: int) -> dict:
    """發起邀約時用：SELECT ... FOR UPDATE 鎖住預約，不 commit。

    不存在丟 NOT_FOUND，不是本人丟 FORBIDDEN，不是 active 丟 RESERVATION_NOT_ACTIVE。
    """
    reservation = _lock(db, reservation_id)
    if reservation.user_id != host_id:
        raise AppError("FORBIDDEN")
    if reservation.status != "active":
        raise AppError("RESERVATION_NOT_ACTIVE")
    return _summary(db, reservation)


def get_reservation_summary(db: Session, reservation_id: int) -> dict:
    """預約摘要，不鎖；不存在丟 NOT_FOUND。"""
    return _summary(db, _get(db, reservation_id))


def get_reservation_summaries(db: Session, reservation_ids: list[int]) -> dict[int, dict]:
    """批次版的 get_reservation_summary，不鎖；給邀約列表與我的邀約用。

    回傳 {reservation_id: 摘要}，每筆格式與 get_reservation_summary 相同；查不到的 id 不放進結果、不丟錯。
    不論幾筆都只查兩次：預約一次、時段資訊一次（venues.get_slot_infos）。
    期末壓測 GET /invitations 逐筆呼叫超過 500 ms，依決議 21 新增，見任務 8 報告（docs/06-stress-test.md）。
    """
    if not reservation_ids:
        return {}
    reservations = db.scalars(select(Reservation).where(Reservation.id.in_(set(reservation_ids)))).all()
    infos = venues_service.get_slot_infos(db, [r.slot_id for r in reservations])
    return {r.id: _summary(db, r, infos[r.slot_id]) for r in reservations}
