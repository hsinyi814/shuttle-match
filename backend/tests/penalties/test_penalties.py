"""扣分與信譽門檻（BR-11；docs/03 第 4 章）。"""
from datetime import datetime

import pytest
from sqlalchemy import func, select, update

from app.auth.models import User
from app.errors import AppError
from app.penalties import service
from app.penalties.models import Penalty
from app.timeutil import TZ
from tests.factories import make_court, make_reservation, make_slot, make_user, make_venue


@pytest.fixture
def reservation(db):
    owner = make_user(db, "owner", role="venue_owner")
    ann = make_user(db, "ann")
    return make_reservation(db, ann, make_slot(db, make_court(db, make_venue(db, owner))))


def _credit(db, user_id):
    db.expire_all()
    return db.get(User, user_id).credit_score


def test_ensure_can_book_threshold(db):
    low = make_user(db, "low", credit=59)
    edge = make_user(db, "edge", credit=60)
    with pytest.raises(AppError) as exc:
        service.ensure_can_book(db, low.id)
    assert exc.value.code == "CREDIT_TOO_LOW"
    service.ensure_can_book(db, edge.id)  # 剛好 60 分可以


def test_apply_penalty_stores_negative_and_deducts(db, reservation):
    result = service.apply_penalty(db, reservation.user_id, "late_cancel", 10, reservation_id=reservation.id)
    db.commit()
    assert result == {"user_id": reservation.user_id, "type": "late_cancel", "points": 10}
    assert db.scalar(select(Penalty.points)) == -10
    assert _credit(db, reservation.user_id) == 90


def test_same_event_only_once(db, reservation):
    uid, rid = reservation.user_id, reservation.id
    assert service.apply_penalty(db, uid, "host_no_show", 20, reservation_id=rid) is not None
    assert service.apply_penalty(db, uid, "host_no_show", 20, reservation_id=rid) is None
    db.commit()
    assert db.scalar(select(func.count()).select_from(Penalty)) == 1
    assert _credit(db, uid) == 80


def test_different_events_both_count(db, reservation):
    uid, rid = reservation.user_id, reservation.id
    service.apply_penalty(db, uid, "late_cancel", 10, reservation_id=rid)
    service.apply_penalty(db, uid, "host_no_show", 20, reservation_id=rid)
    db.commit()
    assert _credit(db, uid) == 70


def test_credit_never_below_zero(db, reservation):
    reservation_user = reservation.user_id
    service.adjust_credit(db, reservation_user, -95, "測試")
    service.apply_penalty(db, reservation_user, "host_no_show", 20, reservation_id=reservation.id)
    db.commit()
    assert _credit(db, reservation_user) == 0


def test_apply_penalty_rejects_bad_arguments(db, reservation):
    uid, rid = reservation.user_id, reservation.id
    with pytest.raises(ValueError):
        service.apply_penalty(db, uid, "late_cancel", -10, reservation_id=rid)  # 要傳正數
    with pytest.raises(ValueError):
        service.apply_penalty(db, uid, "admin_adjust", 10)
    with pytest.raises(ValueError):
        service.apply_penalty(db, uid, "late_cancel", 10)  # 沒帶 reservation_id


def test_adjust_credit_records_reason_and_can_repeat(db, reservation):
    uid = reservation.user_id
    service.adjust_credit(db, uid, 5, "申訴成功")
    service.adjust_credit(db, uid, 5, "申訴成功")  # admin_adjust 不受唯一索引限制
    service.adjust_credit(db, uid, -30, "多次爽約")
    db.commit()
    assert _credit(db, uid) == 80
    records = service.list_penalties(db, uid)
    assert [r["points"] for r in records] == [5, 5, -30]  # 由舊到新；同一交易內 created_at 相同，依 id
    assert records[-1]["reason"] == "多次爽約" and records[-1]["type"] == "admin_adjust"
    assert records[-1]["created_at"].utcoffset().total_seconds() == 8 * 3600


def test_adjust_credit_unknown_user(db):
    with pytest.raises(AppError) as exc:
        service.adjust_credit(db, 999999, 5, "x")
    assert exc.value.code == "NOT_FOUND"


def test_adjust_credit_does_not_commit(db, reservation, session_factory):
    service.adjust_credit(db, reservation.user_id, 5, "x")
    db.rollback()  # 呼叫端回滾，紀錄與分數都不留
    with session_factory() as other:
        assert other.scalar(select(func.count()).select_from(Penalty)) == 0
    assert _credit(db, reservation.user_id) == 100


def test_list_penalties_only_own(db, reservation):
    other = make_user(db, "bob")
    service.apply_penalty(db, reservation.user_id, "late_cancel", 10, reservation_id=reservation.id)
    db.commit()
    assert service.list_penalties(db, other.id) == []
    assert len(service.list_penalties(db, reservation.user_id)) == 1


def test_list_penalties_oldest_first(db, reservation):
    """由舊到新，依 created_at 而不是 id（決議 23；docs/04 5.8：11-19 在前、11-21 在後）。"""
    uid = reservation.user_id
    service.apply_penalty(db, uid, "late_cancel", 10, reservation_id=reservation.id)  # 先寫入，id 較小
    service.adjust_credit(db, uid, 5, "申訴成功")
    db.commit()
    late_cancel, adjust = db.scalars(select(Penalty).where(Penalty.user_id == uid).order_by(Penalty.id)).all()
    # 讓 id 較小的那筆時間比較晚，確認排序看的是 created_at
    db.execute(update(Penalty).where(Penalty.id == late_cancel.id).values(created_at=datetime(2026, 11, 21, 9, 0, tzinfo=TZ)))
    db.execute(update(Penalty).where(Penalty.id == adjust.id).values(created_at=datetime(2026, 11, 19, 10, 0, tzinfo=TZ)))
    db.commit()

    items = service.list_penalties(db, uid)
    assert [p["type"] for p in items] == ["admin_adjust", "late_cancel"]
    assert [p["created_at"].isoformat() for p in items] == ["2026-11-19T10:00:00+08:00", "2026-11-21T09:00:00+08:00"]
