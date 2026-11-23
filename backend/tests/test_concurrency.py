"""併發測試（NFR-03、NFR-04）：多人同時操作時，資料庫的鎖與唯一索引要守得住。"""
import threading
from datetime import time

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app.auth.models import User
from app.deps import CurrentUser
from app.errors import AppError
from app.penalties import service as penalties_service
from app.penalties.models import Penalty
from app.venues import service as venues_service
from app.venues.models import Court
from app.venues.schemas import SlotIn, SlotUpdate
from tests.factories import make_court, make_reservation, make_slot, make_user, make_venue

THREADS = 8


def run_together(session_factory, worker, args_list):
    """讓所有執行緒同時開始，每個執行緒用自己的 Session；回傳每個執行緒的結果。"""
    barrier = threading.Barrier(len(args_list))
    results: list[str] = []

    def target(*args):
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            results.append(worker(session, *args))
        except AppError as exc:
            session.rollback()
            results.append(exc.code)
        except Exception as exc:  # 測試要看到非預期的錯誤
            session.rollback()
            results.append(f"unexpected: {exc!r}")
        finally:
            session.close()

    threads = [threading.Thread(target=target, args=args) for args in args_list]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def test_concurrent_penalty_for_same_event_deducts_once(db, session_factory):
    owner = make_user(db, "owner", role="venue_owner")
    ann = make_user(db, "ann")
    reservation = make_reservation(db, ann, make_slot(db, make_court(db, make_venue(db, owner))))
    uid, rid = ann.id, reservation.id

    def penalize(session):
        result = penalties_service.apply_penalty(session, uid, "host_no_show", 20, reservation_id=rid)
        session.commit()
        return "applied" if result else "skipped"

    results = run_together(session_factory, penalize, [() for _ in range(THREADS)])

    assert sorted(results) == ["applied"] + ["skipped"] * (THREADS - 1)
    assert db.scalar(select(func.count()).select_from(Penalty)) == 1
    db.expire_all()
    assert db.get(User, uid).credit_score == 80


def test_slot_changes_wait_for_court_being_closed(db, session_factory):
    """關場地的交易還沒結束時，開放時段、取消預約釋出時段、新增時段都要等它（docs/04：場地關閉時不可開放時段）。

    否則可能讀到「場地還開著」而把時段設成 open，最後變成已關閉的場地上有開放的時段。
    """
    owner = make_user(db, "owner", role="venue_owner")
    court = make_court(db, make_venue(db, owner))
    closed = make_slot(db, court, status="closed")
    booked = make_slot(db, court, start=time(9, 0), end=time(11, 0), status="booked")
    me = CurrentUser(id=owner.id, nickname=owner.nickname, role="venue_owner")
    court_id, closed_id, booked_id = court.id, closed.id, booked.id

    attempts = {
        "update_slot": lambda s: venues_service.update_slot(s, me, closed_id, SlotUpdate(status="open")),
        "release_slot": lambda s: venues_service.release_slot(s, booked_id),
        "create_slot": lambda s: venues_service.create_slot(
            s, me, court_id, SlotIn(date=closed.slot_date, start_time=time(12, 0), end_time=time(13, 0), price=100)
        ),
    }

    closer = session_factory()  # 模擬 update_court 已改了場地、還沒 commit
    try:
        closer.execute(select(Court).where(Court.id == court_id).with_for_update())
        for name, attempt in attempts.items():
            other = session_factory()
            try:
                other.execute(text("SET lock_timeout = '300ms'"))
                with pytest.raises(OperationalError, match="lock timeout"):
                    attempt(other)
            finally:
                other.rollback()
                other.close()
    finally:
        closer.rollback()
        closer.close()
