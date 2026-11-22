"""邀約測試共用的資料與假方法。

成員 3 的方法還沒合併（CLAUDE.local.md 工作流程第 5 條），這裡用 monkeypatch 換成假的版本，
照約定的簽名與回傳格式寫，直接讀測試資料庫。成員 3 的版本合併後拿掉 member3_calls，改用真的跑。
- penalties.ensure_can_book(db, user_id)
- reservations.lock_active_for_host(db, host_id, reservation_id)
- reservations.get_reservation_summary(db, reservation_id)
- reservations.get_reservation_summaries(db, reservation_ids)（批次版）
- venues.get_venue_coords(db, venue_ids)（ADR-09）
- penalties.apply_penalty(db, user_id, type_, points, *, invitation_id=None, reservation_id=None) -> bool
"""
import itertools
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app.config import settings
from app.errors import AppError
from app.invitations import router as invitations_router
from app.main import app
from app.penalties import service as penalties_service
from app.reservations import service as reservations_service
from app.venues import service as venues_service
from tests.conftest import API, bearer

TPE = ZoneInfo("Asia/Taipei")

_RES_SQL = text(
    "SELECT r.id, r.user_id, r.status, r.total_fee, s.slot_date, s.start_time, s.end_time, "
    "c.court_no, v.id AS venue_id, v.name AS venue_name "
    "FROM reservations r JOIN time_slots s ON s.id = r.slot_id "
    "JOIN courts c ON c.id = s.court_id JOIN venues v ON v.id = c.venue_id "
    "WHERE r.id = :id"
)


def _res_info(row) -> dict:
    """約定的預約資訊格式。"""
    return {
        "id": row.id,
        "user_id": row.user_id,
        "status": row.status,
        "total_fee": row.total_fee,
        "slot_start": datetime.combine(row.slot_date, row.start_time, tzinfo=TPE),
        "slot": {
            "date": row.slot_date,
            "start_time": row.start_time.strftime("%H:%M"),
            "end_time": row.end_time.strftime("%H:%M"),
        },
        "court_no": row.court_no,
        "venue": {"id": row.venue_id, "name": row.venue_name},
    }


def fake_lock_active_for_host(db, host_id, reservation_id):
    row = db.execute(text(_RES_SQL.text + " FOR UPDATE OF r"), {"id": reservation_id}).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND")
    if row.user_id != host_id:
        raise AppError("FORBIDDEN")
    if row.status != "active":
        raise AppError("RESERVATION_NOT_ACTIVE")
    return _res_info(row)


def fake_get_reservation_summary(db, reservation_id):
    row = db.execute(_RES_SQL, {"id": reservation_id}).one_or_none()
    if row is None:
        raise AppError("NOT_FOUND")
    return _res_info(row)


def fake_get_reservation_summaries(db, reservation_ids):
    if not reservation_ids:
        return {}
    rows = db.execute(text(_RES_SQL.text.replace("WHERE r.id = :id", "WHERE r.id = ANY(:ids)")),
                      {"ids": list(reservation_ids)}).all()
    return {row.id: _res_info(row) for row in rows}


def fake_get_venue_coords(db, venue_ids):
    if not venue_ids:
        return {}
    rows = db.execute(text("SELECT id, latitude, longitude FROM venues WHERE id = ANY(:ids)"),
                      {"ids": list(venue_ids)}).all()
    return {r.id: {"latitude": float(r.latitude), "longitude": float(r.longitude)} for r in rows}


def fake_apply_penalty(db, user_id, type_, points, *, invitation_id=None, reservation_id=None):
    """照 docs/03 與決議 12：points 傳正數，存負數；on conflict do nothing，真的插入才扣分；不 commit。"""
    new_id = db.scalar(text(
        "INSERT INTO penalties (user_id, type, points, invitation_id, reservation_id) "
        "VALUES (:u, :t, :p, :i, :r) "
        "ON CONFLICT (user_id, type, COALESCE(invitation_id, 0), COALESCE(reservation_id, 0)) "
        "WHERE type <> 'admin_adjust' DO NOTHING RETURNING id"),
        {"u": user_id, "t": type_, "p": -points, "i": invitation_id, "r": reservation_id})
    if new_id is None:
        return False
    db.execute(text("UPDATE users SET credit_score = GREATEST(0, credit_score - :p) WHERE id = :u"),
               {"p": points, "u": user_id})
    return True


def fake_ensure_can_book(db, user_id):
    score = db.scalar(text("SELECT credit_score FROM users WHERE id = :id"), {"id": user_id})
    if score < settings.credit_min_to_book:
        raise AppError("CREDIT_TOO_LOW")


@pytest.fixture(autouse=True)
def member3_calls(monkeypatch):
    """記錄呼叫，確認用的是約定的簽名。"""
    calls = []

    def spy(name, fn):
        def wrapper(*args, **kwargs):
            calls.append((name, args[1:] + ((kwargs,) if kwargs else ())))  # 第一個參數是 db
            return fn(*args, **kwargs)
        return wrapper

    monkeypatch.setattr(penalties_service, "ensure_can_book", spy("ensure_can_book", fake_ensure_can_book))
    monkeypatch.setattr(penalties_service, "apply_penalty", spy("apply_penalty", fake_apply_penalty))
    monkeypatch.setattr(
        reservations_service, "lock_active_for_host",
        spy("lock_active_for_host", fake_lock_active_for_host), raising=False,
    )
    monkeypatch.setattr(
        reservations_service, "get_reservation_summary",
        spy("get_reservation_summary", fake_get_reservation_summary),
    )
    monkeypatch.setattr(
        reservations_service, "get_reservation_summaries",
        spy("get_reservation_summaries", fake_get_reservation_summaries), raising=False,
    )
    monkeypatch.setattr(
        venues_service, "get_venue_coords", spy("get_venue_coords", fake_get_venue_coords), raising=False,
    )
    return calls


@pytest.fixture
def now_override():
    """把 router 的 get_now 換成固定時間：now_override(dt)。"""
    def set_now(dt: datetime):
        app.dependency_overrides[invitations_router.get_now] = lambda: dt

    yield set_now
    app.dependency_overrides.pop(invitations_router.get_now, None)


class World:
    """建測試資料：一間球館、一個場地；每次 reservation() 開一個新時段。"""

    def __init__(self, db):
        self.db = db
        self._n = itertools.count()
        self.venue_id = db.scalar(text(
            "INSERT INTO venues (owner_id, name, address, latitude, longitude) "
            "VALUES (2, '示範羽球館', '桃園市示範路 1 號', 24.9651, 121.1910) RETURNING id"))
        self.court_id = db.scalar(text(
            "INSERT INTO courts (venue_id, court_no, floor_type) VALUES (:v, 'A1', '木地板') RETURNING id"),
            {"v": self.venue_id})
        db.commit()

    def venue(self, name, lat, lng, court_no="A1") -> int:
        """再開一間球館（指定座標）與一個場地，回傳場地 id，給 reservation(court_id=...) 用。"""
        vid = self.db.scalar(text(
            "INSERT INTO venues (owner_id, name, address, latitude, longitude) "
            "VALUES (2, :n, '地址', :lat, :lng) RETURNING id"), {"n": name, "lat": lat, "lng": lng})
        cid = self.db.scalar(text(
            "INSERT INTO courts (venue_id, court_no) VALUES (:v, :c) RETURNING id"), {"v": vid, "c": court_no})
        self.db.commit()
        return cid

    def reservation(self, user_id=7, start: datetime | None = None, fee=1200, status="active",
                    court_id: int | None = None) -> int:
        """預設開打時間＝3 天後早上 8 點起（台北時間），每次往後錯開 1 小時，同一天最晚 19:00。"""
        if start is None:
            n = next(self._n)
            base = datetime.now(TPE).replace(hour=8, minute=0, second=0, microsecond=0) + timedelta(days=3)
            start = base + timedelta(days=n // 12, hours=n % 12)
        start = start.astimezone(TPE)
        end = start + timedelta(hours=2)
        sid = self.db.scalar(text(
            "INSERT INTO time_slots (court_id, slot_date, start_time, end_time, price, status) "
            "VALUES (:c, :d, :s, :e, :p, 'booked') RETURNING id"),
            {"c": court_id or self.court_id, "d": start.date(), "s": start.time(), "e": end.time(), "p": fee})
        rid = self.db.scalar(text(
            "INSERT INTO reservations (user_id, slot_id, total_fee, status) VALUES (:u, :s, :f, :st) RETURNING id"),
            {"u": user_id, "s": sid, "f": fee, "st": status})
        self.db.commit()
        return rid

    def player(self, account, level_id=3, credit=100) -> int:
        uid = self.db.scalar(text(
            "INSERT INTO users (account, password_hash, nickname, role, level_id, credit_score) "
            "VALUES (:a, 'x', :a, 'player', :l, :c) RETURNING id"),
            {"a": account, "l": level_id, "c": credit})
        self.db.commit()
        return uid

    def set_invitation(self, invitation_id, **cols):
        sets = ", ".join(f"{k} = :{k}" for k in cols)
        self.db.execute(text(f"UPDATE invitations SET {sets} WHERE id = :id"), {**cols, "id": invitation_id})
        self.db.commit()

    def set_user(self, user_id, **cols):
        sets = ", ".join(f"{k} = :{k}" for k in cols)
        self.db.execute(text(f"UPDATE users SET {sets} WHERE id = :id"), {**cols, "id": user_id})
        self.db.commit()

    def scalar(self, sql, **params):
        self.db.rollback()
        return self.db.scalar(text(sql), params)


@pytest.fixture
def world(db):
    return World(db)


def invitation_body(reservation_id, **over):
    body = {"reservation_id": reservation_id, "title": "週五晚間零打", "max_players": 8,
            "min_level_id": 2, "max_level_id": 4}
    body.update(over)
    return body


@pytest.fixture
def make_invitation(client, world):
    """用 API 發起一張邀約單，回傳摘要物件。"""
    def make(host_id=7, fee=1200, start=None, court_id=None, **over):
        rid = world.reservation(user_id=host_id, fee=fee, start=start, court_id=court_id)
        r = client.post(f"{API}/invitations", json=invitation_body(rid, **over), headers=bearer(host_id))
        assert r.status_code == 201, r.json()
        return r.json()
    return make


def utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc)
