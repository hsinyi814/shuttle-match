"""球場、場地、時段與搜尋（UC-03、10、11；docs/04 4.2）。

給其他模組呼叫的函式（都在呼叫端的交易內執行，不 commit）：
- lock_slot、mark_booked、release_slot、get_slot_infos、owner_slot_ids、ensure_venue_owner：給 reservations
- get_venue_locations：給 invitations 依距離排序邀約單（模組間不直接查 venues 表）

鎖的順序一律「先場地、再時段」（update_court 關場地時也是先改場地、再鎖它的開放時段），
同時有人關場地與開放時段、取消預約時，不會把時段開在已關閉的場地上，也不會互相等待而死結。

「曾有預約紀錄的時段不可刪除」由資料庫外鍵保證：reservations.slot_id 不連鎖刪除，
刪除會被資料庫擋下，這裡再轉成 HAS_RESERVATION_HISTORY；venues 因此不用讀預約表。
"""
import math
from datetime import date, datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import transaction
from app.deps import CurrentUser
from app.errors import AppError
from app.timeutil import now_taipei, slot_start_at, today_taipei
from app.venues.models import Court, TimeSlot, Venue

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """兩個經緯度之間的球面距離（公里）。"""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


# ---------- 轉成回應格式 ----------


def _court_dict(court: Court) -> dict:
    return {"id": court.id, "court_no": court.court_no, "floor_type": court.floor_type, "status": court.status}


def _venue_detail(db: Session, venue: Venue) -> dict:
    courts = db.scalars(select(Court).where(Court.venue_id == venue.id).order_by(Court.court_no)).all()
    return {
        "id": venue.id,
        "name": venue.name,
        "address": venue.address,
        "latitude": float(venue.latitude),
        "longitude": float(venue.longitude),
        "open_hours": venue.open_hours,
        "phone": venue.phone,
        "courts": [_court_dict(c) for c in courts],
    }


def _slot_dict(slot: TimeSlot, court_no: str) -> dict:
    return {
        "id": slot.id,
        "court_id": slot.court_id,
        "court_no": court_no,
        "date": slot.slot_date,
        "start_time": slot.start_time.strftime("%H:%M"),
        "end_time": slot.end_time.strftime("%H:%M"),
        "price": slot.price,
        "status": slot.status,
    }


# ---------- 查資料與權限 ----------


def _get_venue(db: Session, venue_id: int) -> Venue:
    venue = db.get(Venue, venue_id)
    if venue is None:
        raise AppError("NOT_FOUND")
    return venue


def _owned_venue(db: Session, user: CurrentUser, venue_id: int) -> Venue:
    venue = _get_venue(db, venue_id)
    if venue.owner_id != user.id:
        raise AppError("FORBIDDEN")
    return venue


def _owned_court(db: Session, user: CurrentUser, court_id: int) -> Court:
    court = db.get(Court, court_id)
    if court is None:
        raise AppError("NOT_FOUND")
    _owned_venue(db, user, court.venue_id)
    return court


def _lock_court(db: Session, court_id: int) -> Court:
    """以 FOR SHARE 鎖住場地並重新讀取：讀到的 status 在交易結束前不會被 update_court 改掉。"""
    return db.scalars(
        select(Court).where(Court.id == court_id).with_for_update(read=True).execution_options(populate_existing=True)
    ).one()


def _court_id_of_slot(db: Session, slot_id: int) -> int:
    court_id = db.scalar(select(TimeSlot.court_id).where(TimeSlot.id == slot_id))
    if court_id is None:
        raise AppError("NOT_FOUND")
    return court_id


def _lock_slot_row(db: Session, slot_id: int) -> TimeSlot:
    slot = db.scalars(
        select(TimeSlot).where(TimeSlot.id == slot_id).with_for_update().execution_options(populate_existing=True)
    ).one_or_none()
    if slot is None:
        raise AppError("NOT_FOUND")
    return slot


# ---------- 搜尋（UC-03） ----------


def search_venues(
    db: Session,
    q: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """關鍵字比對名稱與地址；帶 lat、lng 時依距離由近到遠排序並回傳 distance_km。"""
    if (lat is None) != (lng is None):
        raise AppError("VALIDATION_ERROR", details={"fields": [{"field": "lat", "message": "lat 與 lng 要一起提供"}]})

    stmt = select(Venue)
    keyword = (q or "").strip()
    if keyword:
        stmt = stmt.where(or_(Venue.name.icontains(keyword, autoescape=True),
                              Venue.address.icontains(keyword, autoescape=True)))

    offset = (page - 1) * page_size
    distances: dict[int, float] = {}
    if lat is not None and lng is not None:
        ranked = sorted(
            ((haversine_km(lat, lng, float(v.latitude), float(v.longitude)), v) for v in db.scalars(stmt)),
            key=lambda pair: (pair[0], pair[1].id),
        )
        total = len(ranked)
        rows = ranked[offset: offset + page_size]
        venues = [v for _, v in rows]
        distances = {v.id: round(d, 2) for d, v in rows}
    else:
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        venues = list(db.scalars(stmt.order_by(Venue.id).offset(offset).limit(page_size)))

    min_prices = _min_open_prices(db, [v.id for v in venues])
    items = []
    for v in venues:
        item = {
            "id": v.id, "name": v.name, "address": v.address,
            "latitude": float(v.latitude), "longitude": float(v.longitude),
            "min_price": min_prices.get(v.id),
        }
        if v.id in distances:
            item["distance_km"] = distances[v.id]
        items.append(item)
    return {"items": items, "page": page, "page_size": page_size, "total": total}


def _min_open_prices(db: Session, venue_ids: list[int]) -> dict[int, int]:
    """今天起開放中時段的最低價。"""
    if not venue_ids:
        return {}
    rows = db.execute(
        select(Court.venue_id, func.min(TimeSlot.price))
        .join(TimeSlot, TimeSlot.court_id == Court.id)
        .where(Court.venue_id.in_(venue_ids), TimeSlot.status == "open", TimeSlot.slot_date >= today_taipei())
        .group_by(Court.venue_id)
    ).all()
    return dict(rows)


def get_venue(db: Session, venue_id: int) -> dict:
    return _venue_detail(db, _get_venue(db, venue_id))


def list_slots(
    db: Session,
    venue_id: int,
    day: date | None = None,
    user: CurrentUser | None = None,
    status: str = "open",
    now: datetime | None = None,
) -> list[dict]:
    """某日各場地的時段。status 預設 open，且只回尚未開始的；all 回所有狀態，限該球場的球場方。"""
    venue = _get_venue(db, venue_id)
    if status == "all" and (user is None or venue.owner_id != user.id):
        raise AppError("FORBIDDEN")

    stmt = (
        select(TimeSlot, Court.court_no)
        .join(Court, TimeSlot.court_id == Court.id)
        .where(Court.venue_id == venue_id, TimeSlot.slot_date == (day or today_taipei()))
        .order_by(TimeSlot.start_time, Court.court_no)
    )
    if status != "all":
        stmt = stmt.where(TimeSlot.status == status)
    rows = db.execute(stmt).all()

    current = now or now_taipei()
    return [
        _slot_dict(slot, court_no)
        for slot, court_no in rows
        if status != "open" or slot_start_at(slot.slot_date, slot.start_time) > current
    ]


# ---------- 球場維護（UC-10） ----------


def my_venues(db: Session, user: CurrentUser) -> list[dict]:
    venues = db.scalars(select(Venue).where(Venue.owner_id == user.id).order_by(Venue.id)).all()
    return [_venue_detail(db, v) for v in venues]


def create_venue(db: Session, user: CurrentUser, data) -> dict:
    with transaction(db):
        venue = Venue(owner_id=user.id, **data.model_dump())
        db.add(venue)
        db.flush()
    return _venue_detail(db, venue)


def update_venue(db: Session, user: CurrentUser, venue_id: int, data) -> dict:
    with transaction(db):
        venue = _owned_venue(db, user, venue_id)
        for field, value in data.model_dump().items():
            setattr(venue, field, value)
    return _venue_detail(db, venue)


def create_court(db: Session, user: CurrentUser, venue_id: int, data) -> dict:
    with transaction(db):
        _owned_venue(db, user, venue_id)
        court = Court(venue_id=venue_id, **data.model_dump())
        db.add(court)
        try:
            db.flush()
        except IntegrityError as exc:
            raise AppError("COURT_NO_EXISTS") from exc
        if court.status == "closed":
            _close_open_slots(db, court.id)
    return _court_dict(court)


def update_court(db: Session, user: CurrentUser, court_id: int, data) -> dict:
    """status 改 closed：開放中的時段一併關閉，已預約的不受影響。
    改回 active：時段維持 closed，由球場方自行開放。"""
    with transaction(db):
        court = _owned_court(db, user, court_id)
        was_active = court.status == "active"
        court.court_no = data.court_no
        court.floor_type = data.floor_type
        court.status = data.status
        try:
            db.flush()
        except IntegrityError as exc:
            raise AppError("COURT_NO_EXISTS") from exc
        if was_active and court.status == "closed":
            _close_open_slots(db, court.id)
    return _court_dict(court)


def _close_open_slots(db: Session, court_id: int) -> None:
    slots = db.scalars(
        select(TimeSlot).where(TimeSlot.court_id == court_id, TimeSlot.status == "open").with_for_update()
    ).all()
    for slot in slots:
        slot.status = "closed"


# ---------- 時段與價格（UC-11） ----------


def create_slot(db: Session, user: CurrentUser, court_id: int, data) -> dict:
    if data.end_time <= data.start_time:
        raise AppError("VALIDATION_ERROR", details={"fields": [{"field": "end_time", "message": "結束時間必須晚於開始時間"}]})
    with transaction(db):
        court = _lock_court(db, _owned_court(db, user, court_id).id)
        if court.status != "active":
            raise AppError("COURT_CLOSED")
        slot = TimeSlot(
            court_id=court.id, slot_date=data.date, start_time=data.start_time,
            end_time=data.end_time, price=data.price, status="open",
        )
        db.add(slot)
        try:
            db.flush()
        except IntegrityError as exc:
            raise AppError("SLOT_EXISTS") from exc
        result = _slot_dict(slot, court.court_no)
    return result


def update_slot(db: Session, user: CurrentUser, slot_id: int, data) -> dict:
    """修改價格或開關。已預約的時段不可修改；調價不影響既有預約（預約已記下 total_fee）。"""
    with transaction(db):
        court = _lock_court(db, _owned_court(db, user, _court_id_of_slot(db, slot_id)).id)
        slot = _lock_slot_row(db, slot_id)
        if slot.status == "booked":
            raise AppError("SLOT_TAKEN")
        if data.price is not None:
            slot.price = data.price
        if data.status == "open":
            if court.status != "active":
                raise AppError("COURT_CLOSED")
            slot.status = "open"
        elif data.status == "closed":
            slot.status = "closed"
        result = _slot_dict(slot, court.court_no)
    return result


def delete_slot(db: Session, user: CurrentUser, slot_id: int) -> None:
    """只能刪 open 且從未被預約過的時段；曾被預約的只能關閉。"""
    with transaction(db):
        slot = _lock_slot_row(db, slot_id)
        _owned_court(db, user, slot.court_id)
        if slot.status == "booked":
            raise AppError("SLOT_TAKEN")
        if slot.status == "closed":
            raise AppError("SLOT_NOT_OPEN")
        try:
            db.execute(delete(TimeSlot).where(TimeSlot.id == slot_id))
        except IntegrityError as exc:
            raise AppError("HAS_RESERVATION_HISTORY") from exc


# ---------- 給 reservations 呼叫（不 commit） ----------


def lock_slot(db: Session, slot_id: int) -> dict:
    """以 SELECT ... FOR UPDATE 鎖住時段，回傳鎖定後的狀態；不存在丟 NOT_FOUND。

    回傳：id、status、price、slot_start（帶時區的開打時間）
    """
    slot = _lock_slot_row(db, slot_id)
    return {
        "id": slot.id,
        "status": slot.status,
        "price": slot.price,
        "slot_start": slot_start_at(slot.slot_date, slot.start_time),
    }


def mark_booked(db: Session, slot_id: int) -> None:
    """預約成功後把時段改為 booked（請先 lock_slot）。"""
    _lock_slot_row(db, slot_id).status = "booked"


def release_slot(db: Session, slot_id: int) -> None:
    """取消預約後釋出時段：場地開放時回到 open，場地已關閉時改為 closed。"""
    court = _lock_court(db, _court_id_of_slot(db, slot_id))
    slot = _lock_slot_row(db, slot_id)
    slot.status = "open" if court.status == "active" else "closed"


def get_slot_infos(db: Session, slot_ids: list[int]) -> dict[int, dict]:
    """一次取得多個時段的資訊，給預約的回應格式與權限檢查用。

    每筆：id、date（date 物件）、start_time、end_time（"19:00"）、slot_start（帶時區）、
    court_no、venue {id, name}、owner_id
    """
    if not slot_ids:
        return {}
    rows = db.execute(
        select(TimeSlot, Court.court_no, Venue.id, Venue.name, Venue.owner_id)
        .join(Court, TimeSlot.court_id == Court.id)
        .join(Venue, Court.venue_id == Venue.id)
        .where(TimeSlot.id.in_(list(set(slot_ids))))
    ).all()
    return {
        slot.id: {
            "id": slot.id,
            "date": slot.slot_date,
            "start_time": slot.start_time.strftime("%H:%M"),
            "end_time": slot.end_time.strftime("%H:%M"),
            "slot_start": slot_start_at(slot.slot_date, slot.start_time),
            "court_no": court_no,
            "venue": {"id": venue_id, "name": venue_name},
            "owner_id": owner_id,
        }
        for slot, court_no, venue_id, venue_name, owner_id in rows
    }


def ensure_venue_owner(db: Session, user: CurrentUser, venue_id: int) -> None:
    """球場不存在丟 NOT_FOUND，不是該球場的球場方丟 FORBIDDEN。"""
    _owned_venue(db, user, venue_id)


def owner_slot_ids(
    db: Session, owner_id: int, venue_id: int | None = None, day: date | None = None
) -> list[int]:
    """某球場方名下（可再指定球場、日期）的時段 id，依日期、開始時間、場地排序。"""
    stmt = (
        select(TimeSlot.id)
        .join(Court, TimeSlot.court_id == Court.id)
        .join(Venue, Court.venue_id == Venue.id)
        .where(Venue.owner_id == owner_id)
        .order_by(TimeSlot.slot_date, TimeSlot.start_time, Court.court_no)
    )
    if venue_id is not None:
        stmt = stmt.where(Venue.id == venue_id)
    if day is not None:
        stmt = stmt.where(TimeSlot.slot_date == day)
    return list(db.scalars(stmt))


# ---------- 給 invitations 呼叫 ----------


def get_venue_locations(db: Session, venue_ids: list[int]) -> dict[int, dict]:
    """球場座標，給邀約列表依距離排序（{venue_id: {latitude, longitude}}）。"""
    if not venue_ids:
        return {}
    rows = db.execute(
        select(Venue.id, Venue.latitude, Venue.longitude).where(Venue.id.in_(list(set(venue_ids))))
    ).all()
    return {vid: {"latitude": float(lat), "longitude": float(lng)} for vid, lat, lng in rows}