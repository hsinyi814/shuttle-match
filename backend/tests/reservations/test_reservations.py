"""預約（UC-04、05、08、12；BR-01、02、11、12；docs/04 4.3）。"""
from datetime import time, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

import app.invitations.service as invitations_service
from app.auth.models import User
from app.deps import CurrentUser
from app.errors import AppError
from app.invitations.models import Invitation
from app.penalties.models import Penalty
from app.reservations import service
from app.reservations.models import Reservation
from app.timeutil import slot_start_at, today_taipei
from app.venues.models import TimeSlot
from tests.conftest import API
from tests.factories import make_court, make_reservation, make_slot, make_user, make_venue
from tests.test_concurrency import run_together


@pytest.fixture
def w(db):
    """一位球場方、一間球場、一個 10 天後 19:00 的開放時段（1200 元）、兩位球友。"""
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    court = make_court(db, venue)
    slot = make_slot(db, court, price=1200)
    return SimpleNamespace(owner=owner, venue=venue, court=court, slot=slot,
                           ann=make_user(db, "ann"), bob=make_user(db, "bob"))


def me(user):
    return CurrentUser(id=user.id, nickname=user.nickname, role=user.role)


def start_of(slot):
    return slot_start_at(slot.slot_date, slot.start_time)


def reload(db, model, pk):
    db.expire_all()
    return db.get(model, pk)


# ---------- 預約（UC-04） ----------


def test_book_matches_docs_format(api, db, w):
    r = api.as_user(w.ann).post(f"{API}/reservations", json={"slot_id": w.slot.id})
    assert r.status_code == 201
    body = r.json()
    assert body == {
        "id": body["id"], "status": "active", "pay_status": "unpaid", "total_fee": 1200, "invitation_id": None,
        "slot": {"id": w.slot.id, "date": w.slot.slot_date.isoformat(), "start_time": "19:00",
                 "end_time": "21:00", "court_no": "A1", "venue": {"id": w.venue.id, "name": w.venue.name}},
    }
    assert reload(db, TimeSlot, w.slot.id).status == "booked"


def test_slot_taken(api, db, w):
    assert api.as_user(w.ann).post(f"{API}/reservations", json={"slot_id": w.slot.id}).status_code == 201
    r = api.as_user(w.bob).post(f"{API}/reservations", json={"slot_id": w.slot.id})
    assert r.status_code == 409 and r.json()["code"] == "SLOT_TAKEN"


def test_slot_not_open(api, db, w):
    closed = make_slot(db, w.court, start=time(9, 0), end=time(11, 0), status="closed")
    started = make_slot(db, w.court, day=today_taipei() - timedelta(days=1))
    for slot in (closed, started):
        r = api.as_user(w.ann).post(f"{API}/reservations", json={"slot_id": slot.id})
        assert r.status_code == 409 and r.json()["code"] == "SLOT_NOT_OPEN"


def test_credit_too_low(api, db, w):
    low = make_user(db, "low", credit=59)
    r = api.as_user(low).post(f"{API}/reservations", json={"slot_id": w.slot.id})
    assert r.status_code == 403 and r.json()["code"] == "CREDIT_TOO_LOW"
    edge = make_user(db, "edge", credit=60)
    assert api.as_user(edge).post(f"{API}/reservations", json={"slot_id": w.slot.id}).status_code == 201


def test_only_player_and_slot_must_exist(api, db, w):
    assert api.as_user(w.owner).post(f"{API}/reservations", json={"slot_id": w.slot.id}).status_code == 403
    r = api.as_user(w.ann).post(f"{API}/reservations", json={"slot_id": 999999})
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_price_is_fixed_at_booking(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    w.slot.price = 9999  # 之後球場方調價（測試直接改資料表）
    db.commit()
    assert reload(db, Reservation, rid).total_fee == 1200


def test_concurrent_booking_only_one_succeeds(db, w, session_factory):
    players = [me(make_user(db, f"p{i}")) for i in range(8)]
    slot_id = w.slot.id

    def book(session, player):
        service.create(session, player, slot_id)
        return "ok"

    results = run_together(session_factory, book, [(p,) for p in players])
    assert sorted(results) == ["SLOT_TAKEN"] * 7 + ["ok"]
    live = db.scalar(select(func.count()).select_from(Reservation).where(Reservation.status != "cancelled"))
    assert live == 1


# ---------- 我的預約與詳情（UC-04、12） ----------


def test_list_mine_only_own_with_paging(api, db, w):
    other = make_slot(db, w.court, start=time(9, 0), end=time(11, 0))
    r1 = make_reservation(db, w.ann, w.slot)
    r2 = make_reservation(db, w.ann, other)
    make_reservation(db, w.bob, make_slot(db, w.court, start=time(11, 0), end=time(13, 0)))

    body = api.as_user(w.ann).get(f"{API}/me/reservations").json()
    assert [x["id"] for x in body["items"]] == [r2.id, r1.id] and body["total"] == 2
    body = api.as_user(w.ann).get(f"{API}/me/reservations", params={"page": 2, "page_size": 1}).json()
    assert [x["id"] for x in body["items"]] == [r1.id]


def test_detail_visible_to_booker_and_venue_owner(api, db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    url = f"{API}/reservations/{reservation.id}"
    assert api.as_user(w.ann).get(url).status_code == 200
    assert api.as_user(w.owner).get(url).status_code == 200
    assert api.as_user(w.bob).get(url).json()["code"] == "FORBIDDEN"
    assert api.as_user(make_user(db, "other", role="venue_owner")).get(url).json()["code"] == "FORBIDDEN"
    assert api.as_user(w.ann).get(f"{API}/reservations/999999").json()["code"] == "NOT_FOUND"


def test_invitation_id_comes_from_invitations(api, db, w, monkeypatch):
    reservation = make_reservation(db, w.ann, w.slot)
    monkeypatch.setattr(invitations_service, "invitation_id_for_reservation",
                        lambda db, rid: 12 if rid == reservation.id else None)
    assert api.as_user(w.ann).get(f"{API}/reservations/{reservation.id}").json()["invitation_id"] == 12


def _open_invitation(db, reservation_id, settle_at):
    invitation = Invitation(reservation_id=reservation_id, title="週五零打", max_players=4,
                            min_level_id=1, max_level_id=5, settle_at=settle_at, status="open")
    db.add(invitation)
    db.commit()
    return invitation.id


# ---------- 取消（UC-05、BR-12） ----------


def test_cancel_early_is_free_and_slot_reopens(api, db, w):
    rid = api.as_user(w.ann).post(f"{API}/reservations", json={"slot_id": w.slot.id}).json()["id"]
    r = api.as_user(w.ann).delete(f"{API}/reservations/{rid}")
    assert r.json() == {"id": rid, "status": "cancelled", "late_cancel": False, "penalty_points": 0}
    assert reload(db, TimeSlot, w.slot.id).status == "open"
    assert reload(db, User, w.ann.id).credit_score == 100
    # 釋出後別人可以再預約（部分唯一索引只擋未取消的）
    assert api.as_user(w.bob).post(f"{API}/reservations", json={"slot_id": w.slot.id}).status_code == 201


def test_cancel_within_24_hours_costs_points(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    result = service.cancel(db, me(w.ann), rid, now=start_of(w.slot) - timedelta(hours=3))
    assert result == {"id": rid, "status": "cancelled", "late_cancel": True, "penalty_points": 10}
    assert reload(db, User, w.ann.id).credit_score == 90
    assert db.scalar(select(Penalty.points).where(Penalty.reservation_id == rid)) == -10


def test_cancel_exactly_24_hours_before_is_free(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    result = service.cancel(db, me(w.ann), rid, now=start_of(w.slot) - timedelta(hours=24))
    assert result["late_cancel"] is False and result["penalty_points"] == 0


def test_cannot_cancel_after_start(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    with pytest.raises(AppError) as exc:
        service.cancel(db, me(w.ann), rid, now=start_of(w.slot) + timedelta(minutes=1))
    assert exc.value.code == "RESERVATION_NOT_ACTIVE"


def test_cancel_requires_booker_and_active(api, db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    url = f"{API}/reservations/{reservation.id}"
    assert api.as_user(w.bob).delete(url).json()["code"] == "FORBIDDEN"
    assert api.as_user(w.ann).delete(url).status_code == 200
    r = api.as_user(w.ann).delete(url)
    assert r.status_code == 409 and r.json()["code"] == "RESERVATION_NOT_ACTIVE"


def test_cancel_calls_invitations_in_same_transaction(db, w, monkeypatch):
    calls = []
    monkeypatch.setattr(invitations_service, "cancel_for_reservation",
                        lambda db, rid, now: calls.append(rid))
    reservation = make_reservation(db, w.ann, w.slot)
    service.cancel(db, me(w.ann), reservation.id)
    assert calls == [reservation.id]


def test_cancel_cancels_real_open_invitation(api, db, w):
    """接成員 4 的真實作：預約回應帶 invitation_id，取消預約時開放中的邀約單同步取消（決議 7：取消後仍回 id）。"""
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    iid = _open_invitation(db, rid, start_of(w.slot) - timedelta(hours=2))
    c = api.as_user(w.ann)
    assert c.get(f"{API}/reservations/{rid}").json()["invitation_id"] == iid

    assert c.delete(f"{API}/reservations/{rid}").json()["status"] == "cancelled"
    assert reload(db, Invitation, iid).status == "cancelled"
    assert c.get(f"{API}/reservations/{rid}").json()["invitation_id"] == iid


def test_cancel_blocked_by_real_invitation_past_settle_at(db, w):
    """已過 settle_at、排程還沒跑的 open 邀約單視同鎖定（docs/03 第 3 章），整筆回滾。"""
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    settle_at = start_of(w.slot) - timedelta(hours=2)
    iid = _open_invitation(db, rid, settle_at)
    with pytest.raises(AppError) as exc:
        service.cancel(db, me(w.ann), rid, now=settle_at + timedelta(minutes=1))
    assert exc.value.code == "RESERVATION_HAS_LOCKED_INVITATION"
    assert reload(db, Reservation, rid).status == "active"
    assert reload(db, TimeSlot, w.slot.id).status == "booked"
    assert reload(db, Invitation, iid).status == "open"


def test_locked_invitation_rolls_back_cancel(api, db, w, monkeypatch):
    def locked(db, rid, now):
        raise AppError("RESERVATION_HAS_LOCKED_INVITATION")

    monkeypatch.setattr(invitations_service, "cancel_for_reservation", locked)
    reservation = make_reservation(db, w.ann, w.slot)
    r = api.as_user(w.ann).delete(f"{API}/reservations/{reservation.id}")
    assert r.status_code == 409 and r.json()["code"] == "RESERVATION_HAS_LOCKED_INVITATION"
    assert reload(db, Reservation, reservation.id).status == "active"
    assert reload(db, TimeSlot, w.slot.id).status == "booked"


def test_cancel_when_court_closed_leaves_slot_closed(api, db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    w.court.status = "closed"
    db.commit()
    assert api.as_user(w.ann).delete(f"{API}/reservations/{reservation.id}").status_code == 200
    assert reload(db, TimeSlot, w.slot.id).status == "closed"


# ---------- 球場方（UC-08、12） ----------


def test_owner_list_only_own_and_filters(api, db, w):
    mine = make_reservation(db, w.ann, w.slot)
    other_owner = make_user(db, "other", role="venue_owner")
    make_reservation(db, w.bob, make_slot(db, make_court(db, make_venue(db, other_owner, name="別人的"))))
    url = f"{API}/venue-owner/reservations"
    c = api.as_user(w.owner)

    body = c.get(url).json()
    assert [x["id"] for x in body["items"]] == [mine.id] and body["total"] == 1
    assert c.get(url, params={"status": "cancelled"}).json()["items"] == []
    params = {"venue_id": w.venue.id, "date": w.slot.slot_date.isoformat(), "status": "active"}
    assert [x["id"] for x in c.get(url, params=params).json()["items"]] == [mine.id]
    assert api.as_user(other_owner).get(url, params={"venue_id": w.venue.id}).json()["code"] == "FORBIDDEN"
    assert c.get(url, params={"venue_id": 999999}).json()["code"] == "NOT_FOUND"
    assert api.as_user(w.ann).get(url).status_code == 403


def test_owner_updates_pay_status(api, db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    url = f"{API}/reservations/{reservation.id}/pay-status"
    assert api.as_user(w.owner).patch(url, json={"pay_status": "paid"}).json()["pay_status"] == "paid"
    other = make_user(db, "other", role="venue_owner")
    assert api.as_user(other).patch(url, json={"pay_status": "unpaid"}).json()["code"] == "FORBIDDEN"
    assert api.as_user(w.owner).patch(url, json={"pay_status": "free"}).status_code == 422


def test_host_no_show_deducts_once(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    owner = me(w.owner)
    with pytest.raises(AppError) as exc:
        service.confirm_attendance(db, owner, rid, "no_show", now=start_of(w.slot) - timedelta(hours=1))
    assert exc.value.code == "ATTENDANCE_NOT_ALLOWED_YET"

    result = service.confirm_attendance(db, owner, rid, "no_show", now=start_of(w.slot) + timedelta(hours=3))
    assert result == {"id": rid, "status": "no_show", "penalty": {"type": "host_no_show", "points": 20}}
    assert reload(db, User, w.ann.id).credit_score == 80

    with pytest.raises(AppError) as exc:
        service.confirm_attendance(db, owner, rid, "no_show", now=start_of(w.slot) + timedelta(hours=4))
    assert exc.value.code == "ALREADY_CONFIRMED"
    assert reload(db, User, w.ann.id).credit_score == 80


def test_concurrent_no_show_deducts_once(db, w, session_factory):
    """球場方同時送出兩次「未到」：只有一次成功、只扣一次分（NFR-04；PR #44 審核建議）。"""
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    owner, after_start = me(w.owner), start_of(w.slot) + timedelta(hours=3)

    def no_show(session):
        result = service.confirm_attendance(session, owner, rid, "no_show", now=after_start)
        return "penalized" if result["penalty"] else "no penalty"

    results = run_together(session_factory, no_show, [() for _ in range(2)])
    assert sorted(results) == ["ALREADY_CONFIRMED", "penalized"]
    assert reload(db, User, w.ann.id).credit_score == 80
    penalties = db.scalar(select(func.count()).select_from(Penalty).where(Penalty.reservation_id == rid))
    assert penalties == 1


def test_attended_completes_without_penalty(db, w):
    rid = service.create(db, me(w.ann), w.slot.id)["id"]
    result = service.confirm_attendance(db, me(w.owner), rid, "attended", now=start_of(w.slot) + timedelta(hours=3))
    assert result == {"id": rid, "status": "completed", "penalty": None}
    assert reload(db, User, w.ann.id).credit_score == 100


def test_attendance_api_checks_owner_and_time(api, db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    url = f"{API}/reservations/{reservation.id}/attendance"
    other = make_user(db, "other", role="venue_owner")
    assert api.as_user(other).patch(url, json={"result": "attended"}).json()["code"] == "FORBIDDEN"
    r = api.as_user(w.owner).patch(url, json={"result": "attended"})  # 時段在 10 天後
    assert r.status_code == 409 and r.json()["code"] == "ATTENDANCE_NOT_ALLOWED_YET"


# ---------- 給 invitations 的函式 ----------


def test_lock_active_for_host_and_summary(db, w):
    reservation = make_reservation(db, w.ann, w.slot)
    summary = service.lock_active_for_host(db, w.ann.id, reservation.id)
    db.rollback()
    assert summary == {
        "id": reservation.id, "user_id": w.ann.id, "status": "active", "total_fee": 1200,
        "slot_start": start_of(w.slot),
        "slot": {"date": w.slot.slot_date, "start_time": "19:00", "end_time": "21:00"},
        "court_no": "A1", "venue": {"id": w.venue.id, "name": w.venue.name},
    }
    assert service.get_reservation_summary(db, reservation.id) == summary

    for host_id, rid, code in [
        (w.bob.id, reservation.id, "FORBIDDEN"),
        (w.ann.id, 999999, "NOT_FOUND"),
    ]:
        with pytest.raises(AppError) as exc:
            service.lock_active_for_host(db, host_id, rid)
        assert exc.value.code == code
        db.rollback()

    reservation.status = "cancelled"
    db.commit()
    with pytest.raises(AppError) as exc:
        service.lock_active_for_host(db, w.ann.id, reservation.id)
    assert exc.value.code == "RESERVATION_NOT_ACTIVE"
    db.rollback()
    with pytest.raises(AppError) as exc:
        service.get_reservation_summary(db, 999999)
    assert exc.value.code == "NOT_FOUND"


def _many_reservations(db, w):
    """兩間球場、不同日期與價格、含一筆已取消的預約，回傳預約 id 清單。"""
    other_venue = make_venue(db, w.owner, name="第二球館", latitude=25.0, longitude=121.2)
    other_court = make_court(db, other_venue, court_no="B2")
    return [
        make_reservation(db, w.ann, w.slot).id,
        make_reservation(db, w.bob, make_slot(db, w.court, start=time(9, 0), end=time(11, 0), price=600)).id,
        make_reservation(db, w.ann, make_slot(db, other_court, day=today_taipei() + timedelta(days=3))).id,
        make_reservation(db, w.bob, make_slot(db, other_court, start=time(13, 0), end=time(15, 0)),
                         status="cancelled").id,
    ]


def test_reservation_summaries_match_one_by_one(db, w):
    """批次版和逐筆呼叫 get_reservation_summary 的結果完全一樣；查不到的 id 不放進結果，重複的 id 只回一筆。"""
    ids = _many_reservations(db, w)
    expected = {rid: service.get_reservation_summary(db, rid) for rid in ids}
    db.expire_all()
    assert service.get_reservation_summaries(db, ids + [999999, ids[0]]) == expected
    assert service.get_reservation_summaries(db, [999999]) == {}
    assert service.get_reservation_summaries(db, []) == {}


def test_reservation_summaries_fixed_query_count(db, w):
    """不論幾筆都只查兩次（預約一次、時段資訊一次），不會隨邀約單變多而變慢（任務 8 壓測）。"""
    from sqlalchemy import event

    ids = _many_reservations(db, w)
    engine = db.get_bind()
    counts = []
    for batch in (ids[:1], ids):
        statements = []

        def count(*_args, statements=statements):
            statements.append(1)

        db.expire_all()
        event.listen(engine, "before_cursor_execute", count)
        try:
            service.get_reservation_summaries(db, batch)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        counts.append(len(statements))
    assert counts == [2, 2]
