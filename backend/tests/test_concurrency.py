"""併發測試（NFR-03、NFR-04）：多人同時操作時，資料庫的鎖與唯一索引要守得住。"""
import threading

from sqlalchemy import func, select

from app.auth.models import User
from app.errors import AppError
from app.penalties import service as penalties_service
from app.penalties.models import Penalty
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
