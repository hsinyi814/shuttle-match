"""種子資料：寫入一次、重複執行不重複寫入，並會把示範球場的時段往後補齊。"""
from datetime import timedelta

from sqlalchemy import func, select

import app.seed as seed_module
from app.auth.models import Level, User
from app.auth.security import verify_password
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
