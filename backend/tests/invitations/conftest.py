"""邀約測試共用的資料。

成員 3 的方法都已合併（#42～#44），用真實作跑；member3_calls 只包住真的方法記錄呼叫，
確認 invitations 用的是約定的簽名：
- penalties.ensure_can_book(db, user_id)
- reservations.lock_active_for_host(db, host_id, reservation_id)
- reservations.get_reservation_summary(db, reservation_id)
- reservations.get_reservation_summaries(db, reservation_ids)（批次版，列表與我的邀約用）
- venues.get_venue_locations(db, venue_ids)（ADR-09；決議 20）
- penalties.apply_penalty(db, user_id, type_, points, *, invitation_id=None, reservation_id=None) -> dict | None（決議 19）
列表與我的邀約原本逐筆呼叫 get_reservation_summary（決議 21）；期末壓測超過 500 ms，改呼叫批次版
get_reservation_summaries，見任務 8 報告（docs/06-stress-test.md）。
"""
import itertools
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app.invitations import router as invitations_router
from app.main import app
from app.penalties import service as penalties_service
from app.reservations import service as reservations_service
from app.venues import service as venues_service
from tests.conftest import API, bearer, seed_users

TPE = ZoneInfo("Asia/Taipei")

@pytest.fixture
def db(db, _password_hash):
    """在成員 3 的 db（清空、只有分級）之上放種子使用者（見 tests/conftest.py）。"""
    seed_users(db, _password_hash)
    return db


@pytest.fixture(autouse=True)
def _seeded(db):
    """每個測試都先清空並放種子使用者；有些併發測試只用 session_factory，不直接要 db。"""


@pytest.fixture(autouse=True)
def member3_calls(monkeypatch):
    """包住成員 3 的真實作，記錄呼叫，確認用的是約定的簽名。"""
    calls = []

    def spy(name, fn):
        def wrapper(*args, **kwargs):
            calls.append((name, args[1:] + ((kwargs,) if kwargs else ())))  # 第一個參數是 db
            return fn(*args, **kwargs)
        return wrapper

    for module, name in [
        (penalties_service, "ensure_can_book"),
        (penalties_service, "apply_penalty"),
        (reservations_service, "lock_active_for_host"),
        (reservations_service, "get_reservation_summary"),
        (reservations_service, "get_reservation_summaries"),
        (venues_service, "get_venue_locations"),
    ]:
        monkeypatch.setattr(module, name, spy(name, getattr(module, name)))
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
