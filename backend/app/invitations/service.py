"""零打邀約服務。

已實作：發起 create、報名 join；給 reservations 的 cancel_for_reservation、invitation_id_for_reservation（任務 3）；
退出 leave、取消 cancel（任務 4）；結算 settle_due、settle（任務 5）；列表、詳情、我的邀約（任務 3b）；
確認出席與參加者付款狀態（任務 6）。docs/04 4.4 的端點全部是真實作。

模組依賴（docs/01 3.1、docs/03 ADR-07）：
- reservations 和 invitations 互相呼叫，所以 reservations 一律在函式內 import（見 _reservations()），
  不放在檔案最上方，避免循環匯入。
- 不讀其他模組的表：預約與時段資訊找 reservations，使用者與分級找 auth，信譽門檻找 penalties，
  球場座標找 venues（ADR-09）。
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


# ---- 列表、詳情、我的邀約（UC-07；docs/04 4.4、5.4、5.5；決議 2、5；NFR-06；ADR-09） ----

def _venues():
    """venues.service（ADR-09：只用來取球場座標）。venues 不 import invitations，放在函式內只是和 _reservations() 一致。"""
    from app.venues import service as venues_service

    return venues_service


def _distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """兩點的大圓距離（haversine，公里）。"""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _reservation_summaries(db: Session, reservation_ids: list[int]) -> dict[int, dict]:
    """逐筆呼叫 reservations.get_reservation_summary（決議 21，不用批次版）。

    回傳 {reservation_id: 預約資訊}；查不到的（NOT_FOUND）不放進結果、不丟錯，其他錯誤照常往外丟。
    呼叫次數等於候選邀約單數；期末壓測會把 GET /invitations 納入，超過 500 ms 再改批次版。
    """
    reservations_service = _reservations()
    infos: dict[int, dict] = {}
    for rid in reservation_ids:
        try:
            infos[rid] = reservations_service.get_reservation_summary(db, rid)
        except AppError as exc:
            if exc.code != "NOT_FOUND":
                raise
    return infos


def _page(items: list, page: int, page_size: int, build) -> dict:
    start = (page - 1) * page_size
    return {
        "items": [build(x) for x in items[start:start + page_size]],
        "page": page,
        "page_size": page_size,
        "total": len(items),
    }


def list_invitations(
    db: Session, now: datetime, date=None, level_id: int | None = None,
    lat: float | None = None, lng: float | None = None, page: int = 1, page_size: int = 20,
) -> dict:
    """預設只回開放中且未過 settle_at 的（決議 2）。

    日期、球場座標都在別的模組，所以先從自己的表取出開放中的單，再逐筆向 reservations 取預約摘要（決議 21）、
    一次向 venues 取座標（決議 20），
    在程式裡篩選、排序、分頁。帶 lat、lng 依距離由近到遠；沒帶依開打時間由早到晚。
    """
    if (lat is None) != (lng is None):
        raise _validation_error("lat" if lat is None else "lng", "lat 和 lng 要一起帶")
    wanted = None
    if level_id is not None:
        wanted = auth_service.get_level(db, level_id)
        if wanted is None:
            raise _validation_error("level_id", "分級不存在")

    stmt = select(Invitation).where(Invitation.status == "open", Invitation.settle_at > now).order_by(Invitation.id)
    candidates = list(db.scalars(stmt))
    infos = _reservation_summaries(db, [inv.reservation_id for inv in candidates])
    rows = [(inv, infos[inv.reservation_id]) for inv in candidates if inv.reservation_id in infos]

    if date is not None:
        rows = [(inv, res) for inv, res in rows if res["slot"]["date"] == date]
    if wanted is not None:
        # 用分級的 sort_order 比對範圍，不是 id（決議 5）
        levels: dict[int, int] = {}

        def order(lid: int) -> int:
            if lid not in levels:
                levels[lid] = auth_service.get_level(db, lid)["sort_order"]
            return levels[lid]

        rows = [
            (inv, res) for inv, res in rows
            if order(inv.min_level_id) <= wanted["sort_order"] <= order(inv.max_level_id)
        ]

    if lat is not None:
        coords = _venues().get_venue_locations(db, sorted({res["venue"]["id"] for _, res in rows}))

        def distance(item):
            c = coords.get(item[1]["venue"]["id"])
            # 查不到座標的排在最後
            return (0, _distance_km(lat, lng, c["latitude"], c["longitude"])) if c else (1, 0.0)

        rows.sort(key=lambda item: (distance(item), item[1]["slot_start"], item[0].id))
    else:
        rows.sort(key=lambda item: (item[1]["slot_start"], item[0].id))
    return _page(rows, page, page_size, lambda item: _summary(db, item[0], item[1]))


def my_invitations(db: Session, user: CurrentUser, page: int = 1, page_size: int = 20) -> dict:
    """我發起的與我參加的（發起人也有參加紀錄），任何狀態；依開打時間由新到舊。"""
    stmt = (
        select(Invitation)
        .join(Participation, Participation.invitation_id == Invitation.id)
        .where(Participation.user_id == user.id)
    )
    mine = list(db.scalars(stmt))
    infos = _reservation_summaries(db, [inv.reservation_id for inv in mine])
    rows = [(inv, infos[inv.reservation_id]) for inv in mine if inv.reservation_id in infos]
    rows.sort(key=lambda item: (item[1]["slot_start"], item[0].id), reverse=True)
    return _page(rows, page, page_size, lambda item: _summary(db, item[0], item[1]))


def get_detail(db: Session, user: CurrentUser, invitation_id: int) -> dict:
    """摘要物件加上參加者與我的狀態（docs/04 5.5）。

    參加者只回暱稱、分級名稱與是否為發起人，不回帳號或 user_id（NFR-06）。
    查看者是發起人時，每筆另外附 user_id、attend_status、pay_status，給 S-10 確認出席與更新付款（docs/04 5.5）。
    發起人排第一，其餘依報名先後。
    """
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise AppError("NOT_FOUND")
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    host_id = res["user_id"]
    parts = list(db.scalars(
        select(Participation).where(Participation.invitation_id == inv.id)
        .order_by(Participation.joined_at, Participation.id)
    ))
    parts.sort(key=lambda p: p.user_id != host_id)  # 穩定排序：發起人移到第一位

    level_names: dict[int, str] = {}

    def level_name(level_id: int | None) -> str | None:
        if level_id is None:
            return None
        if level_id not in level_names:
            level = auth_service.get_level(db, level_id)
            level_names[level_id] = level["name"] if level else None
        return level_names[level_id]

    viewer_is_host = user.id == host_id
    participants = []
    for p in parts:
        brief = auth_service.get_user_brief(db, p.user_id) or {"nickname": "", "level_id": None}
        item = {"nickname": brief["nickname"], "level": level_name(brief["level_id"]), "is_host": p.user_id == host_id}
        if viewer_is_host:
            item.update(user_id=p.user_id, attend_status=p.attend_status, pay_status=p.pay_status)
        participants.append(item)
    if viewer_is_host:
        my_status = "host"
    elif any(p.user_id == user.id for p in parts):
        my_status = "joined"
    else:
        my_status = "not_joined"
    return {**_summary(db, inv, res), "participants": participants, "my_status": my_status}


# ---- 確認出席與參加者付款狀態（UC-08；docs/03 confirm_attendance；docs/04 5.6；決議 4、12；BR-09） ----

def confirm_attendance(db: Session, user: CurrentUser, invitation_id: int, data, now: datetime) -> dict:
    """發起人標記發起人以外每位參加者出席或未出席；未出席扣信譽分，邀約單改成 completed，同一交易提交。

    順序：鎖單（不存在 NOT_FOUND）→ 不是發起人 FORBIDDEN → 已完成 ALREADY_CONFIRMED（決議 4）→
    不是 locked 或還沒開打 ATTENDANCE_NOT_ALLOWED_YET → marks 不剛好涵蓋發起人以外的參加者 VALIDATION_ERROR。
    重複送出：第二次在鎖單後看到 completed，回 ALREADY_CONFIRMED；扣分另有 penalties 的唯一約束擋（NFR-04）。
    """
    inv = _lock(db, invitation_id)
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    host_id = res["user_id"]
    if host_id != user.id:
        raise AppError("FORBIDDEN")
    if inv.status == "completed":
        raise AppError("ALREADY_CONFIRMED")
    if inv.status != "locked" or now < res["slot_start"]:
        raise AppError("ATTENDANCE_NOT_ALLOWED_YET")

    parts = {p.user_id: p for p in db.scalars(select(Participation).where(Participation.invitation_id == inv.id))}
    others = set(parts) - {host_id}
    marked = [m.user_id for m in data.marks]
    if len(marked) != len(set(marked)):
        raise _validation_error("marks", "同一位參加者重複標記")
    if set(marked) != others:
        missing = sorted(others - set(marked))
        extra = sorted(set(marked) - others)
        raise AppError(
            "VALIDATION_ERROR",
            details={"fields": [{"field": "marks", "message": "必須剛好涵蓋發起人以外的所有參加者"}],
                     "missing_user_ids": missing, "unexpected_user_ids": extra},
        )

    applied = []
    for m in data.marks:
        parts[m.user_id].attend_status = m.result
        if m.result == "no_show":
            penalty = penalties_service.apply_penalty(
                db, m.user_id, "participant_no_show", settings.penalty_participant, invitation_id=inv.id
            )
            if penalty:  # 回傳 dict 表示這次真的扣了；已經扣過回 None，不再列出（決議 19）
                applied.append(
                    {"user_id": m.user_id, "type": "participant_no_show", "points": settings.penalty_participant}
                )
    inv.status = "completed"
    db.commit()
    # 回應的 points 是正數，表示扣了幾分（決議 12）
    return {"status": "completed", "penalties": applied}


def set_participant_pay_status(
    db: Session, user: CurrentUser, invitation_id: int, user_id: int, pay_status: str
) -> dict:
    """發起人更新參加者的付款狀態（含發起人自己）。不存在 NOT_FOUND → 不是發起人 FORBIDDEN → 不是參加者 NOT_FOUND。"""
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise AppError("NOT_FOUND")
    res = _reservations().get_reservation_summary(db, inv.reservation_id)
    if res["user_id"] != user.id:
        raise AppError("FORBIDDEN")
    part = db.scalar(
        select(Participation).where(Participation.invitation_id == inv.id, Participation.user_id == user_id)
    )
    if part is None:
        raise AppError("NOT_FOUND")
    part.pay_status = pay_status
    db.commit()
    return {"invitation_id": inv.id, "user_id": user_id, "pay_status": pay_status}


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
