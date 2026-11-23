"""結算排程（UC-13）：每分鐘呼叫 invitations.settle_due，出錯不會讓排程停掉。"""
from datetime import time, timedelta

import app.invitations.service as invitations_service
from app import scheduler
from app.invitations.models import Invitation
from app.timeutil import now_taipei
from tests.factories import make_court, make_reservation, make_slot, make_user, make_venue


def test_tick_calls_settle_due_with_taipei_time(db, session_factory, monkeypatch):
    calls = []

    def fake_settle_due(session, now):
        calls.append(now)
        return 2

    monkeypatch.setattr(invitations_service, "settle_due", fake_settle_due)
    assert scheduler.tick(session_factory) == 2
    assert len(calls) == 1 and calls[0].utcoffset() == timedelta(hours=8)


def test_tick_survives_errors(db, session_factory, monkeypatch):
    def broken(session, now):
        raise RuntimeError("資料庫暫時斷線")

    monkeypatch.setattr(invitations_service, "settle_due", broken)
    assert scheduler.tick(session_factory) == 0


def test_tick_locks_due_invitations_for_real(db, session_factory):
    """接成員 4 的真實作：過了 settle_at 的 open 邀約單會被鎖定，還沒到的不動；再跑一次不會重複鎖定。"""
    owner = make_user(db, "owner", role="venue_owner")
    court = make_court(db, make_venue(db, owner))
    ann = make_user(db, "ann")
    now = now_taipei()
    due, later = [
        Invitation(reservation_id=make_reservation(db, ann, make_slot(db, court, start=start)).id,
                   title="零打", max_players=4, min_level_id=1, max_level_id=5, settle_at=settle_at)
        for start, settle_at in ((time(9, 0), now - timedelta(minutes=1)), (time(19, 0), now + timedelta(hours=1)))
    ]
    db.add_all([due, later])
    db.commit()

    assert scheduler.tick(session_factory) == 1
    assert scheduler.tick(session_factory) == 0
    db.expire_all()
    assert (due.status, due.locked_headcount) == ("locked", 0) and later.status == "open"


def test_start_is_idempotent():
    try:
        scheduler.start()
        first = scheduler._scheduler
        scheduler.start()
        assert scheduler._scheduler is first
        assert first.get_job(scheduler.JOB_ID) is not None
    finally:
        scheduler.shutdown()
    assert scheduler._scheduler is None
