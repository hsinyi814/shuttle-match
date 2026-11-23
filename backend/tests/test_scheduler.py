"""結算排程（UC-13）：每分鐘呼叫 invitations.settle_due，出錯不會讓排程停掉。"""
from datetime import timedelta

import app.invitations.service as invitations_service
from app import scheduler


def test_tick_calls_settle_due_with_taipei_time(db, session_factory, monkeypatch):
    calls = []

    def fake_settle_due(session, now):
        calls.append(now)
        return 2

    monkeypatch.setattr(invitations_service, "settle_due", fake_settle_due, raising=False)
    assert scheduler.tick(session_factory) == 2
    assert len(calls) == 1 and calls[0].utcoffset() == timedelta(hours=8)


def test_tick_survives_errors(db, session_factory, monkeypatch):
    def broken(session, now):
        raise RuntimeError("資料庫暫時斷線")

    monkeypatch.setattr(invitations_service, "settle_due", broken, raising=False)
    assert scheduler.tick(session_factory) == 0


def test_tick_without_settle_due_does_nothing(session_factory, monkeypatch):
    monkeypatch.delattr(invitations_service, "settle_due", raising=False)
    assert scheduler.tick(session_factory) == 0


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
