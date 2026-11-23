"""種子資料：寫入一次、重複執行不重複寫入，並會把示範球場的時段往後補齊。"""
from datetime import timedelta

from sqlalchemy import func, select

import app.seed as seed_module
from app.auth.models import Level, User
from app.config import settings
from app.timeutil import today_taipei
from app.venues.models import TimeSlot, Venue


def _seed_fresh(db, session_factory, monkeypatch):
    db.execute(Level.__table__.delete())  # db fixture 已放五個分級，先清掉才會寫入
    db.commit()
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)


def test_seed_is_idempotent(db, session_factory, monkeypatch):
    _seed_fresh(db, session_factory, monkeypatch)
    per_run = 2 * 2 * len(seed_module.SLOT_TIMES) * seed_module.SLOT_DAYS  # 兩間球場 × 兩個場地

    assert seed_module.seed() == (True, per_run)
    assert seed_module.seed() == (False, 0)

    assert db.scalar(select(func.count()).select_from(Level)) == 5
    roles = dict(db.execute(select(User.account, User.role)).all())
    assert roles["admin"] == "admin" and roles["owner1"] == "venue_owner" and roles["ann"] == "player"
    assert db.scalar(select(User.status).where(User.account == "owner2")) == "pending"
    assert db.scalar(select(func.count()).select_from(Venue)) == 2
    assert db.scalar(select(func.count()).select_from(TimeSlot)) == per_run


def test_seed_ids_match_mock_login(db, session_factory, monkeypatch):
    """JWT 合併前假登入用 id 1、2、7；id 7 必須是可預約的球友，低信譽展示帳號另外放。"""
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()

    users = {u.id: u for u in db.scalars(select(User))}
    assert users[1].role == "admin" and users[2].role == "venue_owner"
    assert users[7].role == "player" and users[7].credit_score >= settings.credit_min_to_book
    eve = next(u for u in users.values() if u.account == "eve")
    assert eve.credit_score < settings.credit_min_to_book


def test_seed_extends_slots_without_refilling_gaps(db, session_factory, monkeypatch):
    _seed_fresh(db, session_factory, monkeypatch)
    seed_module.seed()
    tomorrow = today_taipei() + timedelta(days=1)

    # 模擬開發庫放了幾天：最後 3 天的時段還沒上架；球場方刪掉了明天的時段
    cutoff = tomorrow + timedelta(days=seed_module.SLOT_DAYS - 3)
    db.execute(TimeSlot.__table__.delete().where(TimeSlot.slot_date >= cutoff))
    db.execute(TimeSlot.__table__.delete().where(TimeSlot.slot_date == tomorrow))
    db.commit()

    created, added = seed_module.seed()
    assert created is False and added == 2 * 2 * len(seed_module.SLOT_TIMES) * 3
    last_day = tomorrow + timedelta(days=seed_module.SLOT_DAYS - 1)
    assert db.scalar(select(func.max(TimeSlot.slot_date))) == last_day
    assert db.scalar(select(func.count()).select_from(TimeSlot).where(TimeSlot.slot_date == tomorrow)) == 0
