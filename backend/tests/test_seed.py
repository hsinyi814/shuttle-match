"""種子資料：寫入一次、重複執行不重複寫入，並會把示範球場的時段往後補齊。"""
from datetime import timedelta

from sqlalchemy import func, select

import app.seed as seed_module
from app.auth.models import Level, User
from app.auth.security import verify_password
from app.config import settings
from app.timeutil import slot_start_at, today_taipei
from app.invitations.models import Invitation, Participation
from app.reservations.models import Reservation
from app.venues.models import Court, TimeSlot, Venue


def _seed_fresh(db, session_factory, monkeypatch):
    db.execute(Level.__table__.delete())  # db fixture 已放五個分級，先清掉才會寫入
    db.commit()
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)


def test_seed_is_idempotent(db, session_factory, monkeypatch):
    _seed_fresh(db, session_factory, monkeypatch)
    venues, courts_each = len(seed_module.VENUES), 2
    per_run = venues * courts_each * len(seed_module.SLOT_TIMES) * seed_module.SLOT_DAYS

    assert seed_module.seed() == (True, per_run)
    assert seed_module.seed() == (False, 0)

    assert db.scalar(select(func.count()).select_from(Level)) == 5
    roles = dict(db.execute(select(User.account, User.role)).all())
    assert roles["admin"] == "admin" and roles["owner1"] == "venue_owner" and roles["ann"] == "player"
    assert db.scalar(select(User.status).where(User.account == "owner2")) == "pending"
    assert db.scalar(select(func.count()).select_from(Venue)) == venues
    assert db.scalar(select(func.count()).select_from(TimeSlot)) == per_run


def test_seed_accounts_can_log_in(db, session_factory, monkeypatch):
    """種子帳號的密碼用 auth.service.hash_password 雜湊（決議 24），可以用文件上的密碼登入。"""
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()

    users = {u.account: u for u in db.scalars(select(User))}
    for account, password, *_ in seed_module.USERS:
        assert verify_password(password, users[account].password_hash), account
    assert users["eve"].credit_score < settings.credit_min_to_book  # 展示 CREDIT_TOO_LOW
    assert all(u.credit_score >= settings.credit_min_to_book for a, u in users.items() if a != "eve")


def test_seed_extends_slots_without_refilling_gaps(db, session_factory, monkeypatch):
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()
    tomorrow = today_taipei() + timedelta(days=1)

    # 模擬開發庫放了幾天：最後 3 天的時段還沒上架；球場方刪掉了明天還開放的時段（已被示範預約的刪不掉）
    cutoff = tomorrow + timedelta(days=seed_module.SLOT_DAYS - 3)
    db.execute(TimeSlot.__table__.delete().where(TimeSlot.slot_date >= cutoff))
    db.execute(TimeSlot.__table__.delete().where(TimeSlot.slot_date == tomorrow, TimeSlot.status == "open"))
    db.commit()

    created, added = seed_module.seed()
    assert created is False and added == len(seed_module.VENUES) * 2 * len(seed_module.SLOT_TIMES) * 3
    last_day = tomorrow + timedelta(days=seed_module.SLOT_DAYS - 1)
    assert db.scalar(select(func.max(TimeSlot.slot_date))) == last_day
    assert db.scalar(select(func.count()).select_from(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.status == "open")) == 0


def test_seed_creates_demo_invitations(db, session_factory, monkeypatch):
    """示範邀約：每場有發起人的預約（時段改為 booked、記下當下價格）、結算時間在開打前兩小時、
    參加者（含發起人）人數符合設定，而且已報名的人都在分級範圍內、信譽夠高。"""
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()
    today = today_taipei()

    assert db.scalar(select(func.count()).select_from(Invitation)) == len(seed_module.DEMO_INVITATIONS)
    assert db.scalar(select(func.count()).select_from(Reservation)) == len(seed_module.DEMO_INVITATIONS)

    levels = {lv.id: lv.sort_order for lv in db.scalars(select(Level))}
    users = {u.id: u for u in db.scalars(select(User))}
    for host, venue_name, court_no, days, start, title, max_players, min_level, max_level, joiners in seed_module.DEMO_INVITATIONS:
        inv = db.scalar(select(Invitation).where(Invitation.title == title))
        res = db.get(Reservation, inv.reservation_id)
        slot = db.get(TimeSlot, res.slot_id)
        court = db.get(Court, slot.court_id)

        assert users[res.user_id].account == host and res.status == "active"
        assert slot.status == "booked" and res.total_fee == slot.price
        assert slot.slot_date == today + timedelta(days=days) and slot.start_time == start
        assert court.court_no == court_no and db.get(Venue, court.venue_id).name == venue_name
        assert inv.status == "open" and inv.max_players == max_players
        assert inv.settle_at == slot_start_at(slot.slot_date, slot.start_time) - timedelta(hours=settings.settle_hours)

        members = [users[p.user_id] for p in db.scalars(select(Participation).where(Participation.invitation_id == inv.id))]
        assert sorted(u.account for u in members) == sorted([host, *joiners])
        assert len(members) <= max_players
        for u in members:
            assert min_level <= levels[u.level_id] <= max_level, (title, u.account)  # 分級在範圍內
            assert u.credit_score >= settings.credit_min_to_book, (title, u.account)  # 信譽夠才報得了名


def test_seed_demo_invitations_only_on_first_run(db, session_factory, monkeypatch):
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()
    seed_module.seed()
    assert db.scalar(select(func.count()).select_from(Invitation)) == len(seed_module.DEMO_INVITATIONS)
