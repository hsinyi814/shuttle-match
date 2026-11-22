"""結算（任務 5；UC-13；docs/03 settle_due；docs/04 4.4；決議 2、8；ADR-04；NFR-03、NFR-04）。"""
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.invitations import service as inv_service
from tests.conftest import API, bearer, headers

INV = f"{API}/invitations"
ADMIN = headers("admin")


def _join(client, inv_id, user_id=9):
    return client.post(f"{INV}/{inv_id}/join", headers=bearer(user_id))


def _settle(client, inv_id, h=ADMIN):
    return client.post(f"{API}/admin/invitations/{inv_id}/settle", headers=h)


def _row(world, inv_id):
    world.db.rollback()
    return world.db.execute(
        text("SELECT status, locked_headcount, locked_at FROM invitations WHERE id = :i"), {"i": inv_id}
    ).one()


def _due(world, inv_id, seconds_ago=1):
    """把 settle_at 改到過去，讓排程會處理它。"""
    world.set_invitation(inv_id, settle_at=datetime.now(timezone.utc) - timedelta(seconds=seconds_ago))


def _race(fns):
    barrier = threading.Barrier(len(fns))
    results = [None] * len(fns)

    def worker(i):
        barrier.wait()
        results[i] = fns[i]()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(len(fns))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


# ---- settle_due（排程） ----

def test_settle_due_locks_only_due_open_invitations(client, make_invitation, world, db):
    due = make_invitation()
    _join(client, due["id"], 9)
    not_yet = make_invitation()
    cancelled = make_invitation()
    already = make_invitation()
    _due(world, due["id"])
    _due(world, cancelled["id"])
    _due(world, already["id"])
    world.set_invitation(cancelled["id"], status="cancelled")
    old_locked_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    world.set_invitation(already["id"], status="locked", locked_headcount=1, locked_at=old_locked_at)

    now = datetime.now(timezone.utc)
    assert inv_service.settle_due(db, now) == 1

    status, headcount, locked_at = _row(world, due["id"])
    assert (status, headcount) == ("locked", 2) and locked_at == now
    assert _row(world, not_yet["id"]).status == "open"
    assert _row(world, cancelled["id"]).status == "cancelled"
    assert tuple(_row(world, already["id"])) == ("locked", 1, old_locked_at)


def test_settle_due_includes_exactly_settle_at(make_invitation, world, db):
    inv = make_invitation()
    settle_at = datetime.fromisoformat(inv["settle_at"]).astimezone(timezone.utc)
    assert inv_service.settle_due(db, settle_at - timedelta(seconds=1)) == 0
    assert inv_service.settle_due(db, settle_at) == 1


def test_settle_due_twice_is_noop(client, make_invitation, world, db):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    _due(world, inv["id"])
    first_now = datetime.now(timezone.utc)
    assert inv_service.settle_due(db, first_now) == 1
    assert inv_service.settle_due(db, first_now + timedelta(minutes=1)) == 0
    status, headcount, locked_at = _row(world, inv["id"])
    assert (status, headcount, locked_at) == ("locked", 2, first_now)  # locked_at 沒被第二次覆蓋


def test_settle_due_commits(make_invitation, world, session_factory):
    """排程只要開 session 呼叫，settle_due 自己 commit。"""
    inv = make_invitation()
    _due(world, inv["id"])
    with session_factory() as s:
        inv_service.settle_due(s, datetime.now(timezone.utc))
    # 換一個 session 讀得到
    assert _row(world, inv["id"]).status == "locked"


def test_settle_due_nothing_to_do(db):
    assert inv_service.settle_due(db, datetime.now(timezone.utc)) == 0


def test_settle_due_concurrent_runs_lock_each_once(make_invitation, world, session_factory):
    """5 個排程同時跑，6 張到期的單每張只鎖一次，回傳總和是 6（NFR-04）。"""
    invs = [make_invitation() for _ in range(6)]
    for inv in invs:
        _due(world, inv["id"])
    now = datetime.now(timezone.utc)

    def run():
        with session_factory() as s:
            return inv_service.settle_due(s, now)

    results = _race([run for _ in range(5)])
    assert sum(results) == 6
    assert all(_row(world, inv["id"]).status == "locked" for inv in invs)


def test_settle_due_skips_row_being_joined(make_invitation, world, session_factory, client):
    """有人正在報名（鎖住這張單）時，排程這一輪跳過它、不會卡住；下一輪再鎖，人數含剛報名的人。"""
    from app.invitations.models import Invitation, Participation

    inv = make_invitation()
    other = make_invitation()
    _due(world, inv["id"])
    _due(world, other["id"])
    joining = session_factory()
    try:
        joining.get(Invitation, inv["id"], with_for_update=True)
        joining.add(Participation(invitation_id=inv["id"], user_id=9))
        joining.flush()
        with session_factory() as s:
            assert inv_service.settle_due(s, datetime.now(timezone.utc)) == 1  # 只鎖到 other
        joining.commit()
    finally:
        joining.close()
    with session_factory() as s:
        assert inv_service.settle_due(s, datetime.now(timezone.utc)) == 1
    assert tuple(_row(world, inv["id"]))[:2] == ("locked", 2)


def test_after_settle_due_cannot_join(client, make_invitation, world, db):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    _due(world, inv["id"])
    inv_service.settle_due(db, datetime.now(timezone.utc))
    eve = world.player("eve", level_id=3)
    assert _join(client, inv["id"], eve).json()["code"] == "INVITATION_CLOSED"


# ---- POST /admin/invitations/{id}/settle（手動結算，決議 8） ----

def test_manual_settle_before_settle_at(client, make_invitation, world, now_override):
    """不檢查 settle_at：還沒到結算時間也能鎖定（展示用）。"""
    inv = make_invitation(fee=1000)
    _join(client, inv["id"], 9)
    dan = world.player("dan", level_id=3)
    _join(client, inv["id"], dan)
    fixed = datetime(2026, 11, 22, 9, 30, tzinfo=timezone.utc)
    now_override(fixed)
    r = _settle(client, inv["id"])
    assert r.status_code == 200
    assert r.json() == {
        "id": inv["id"], "status": "locked", "locked_headcount": 3,
        "locked_at": "2026-11-22T17:30:00+08:00", "per_person_fee": 334,
    }
    assert tuple(_row(world, inv["id"]))[:2] == ("locked", 3)


def test_manual_settle_twice_returns_current_state(client, make_invitation, now_override):
    inv = make_invitation()
    now_override(datetime(2026, 11, 22, 9, 0, tzinfo=timezone.utc))
    first = _settle(client, inv["id"]).json()
    now_override(datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc))
    second = _settle(client, inv["id"])
    assert second.status_code == 200 and second.json() == first  # locked_at 不變


def test_manual_settle_already_locked_by_scheduler(client, make_invitation, world, db):
    inv = make_invitation()
    _due(world, inv["id"])
    inv_service.settle_due(db, datetime.now(timezone.utc))
    r = _settle(client, inv["id"])
    assert r.status_code == 200 and r.json()["status"] == "locked" and r.json()["locked_headcount"] == 1


@pytest.mark.parametrize("status", ["cancelled", "completed"])
def test_manual_settle_closed(client, make_invitation, world, status):
    inv = make_invitation()
    world.set_invitation(inv["id"], status=status)
    r = _settle(client, inv["id"])
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_CLOSED"
    assert _row(world, inv["id"]).status == status


def test_manual_settle_not_found(client):
    r = _settle(client, 999)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("role", ["player", "venue_owner"])
def test_manual_settle_admin_only(client, make_invitation, world, role):
    inv = make_invitation()
    r = _settle(client, inv["id"], headers(role))
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert _row(world, inv["id"]).status == "open"


def test_manual_settle_concurrent(client, make_invitation, world):
    """同時按 5 次手動結算：都回 200、內容相同，locked_at 只寫一次。"""
    inv = make_invitation()
    results = _race([lambda: _settle(client, inv["id"]) for _ in range(5)])
    assert all(r.status_code == 200 for r in results)
    assert len({r.json()["locked_at"] for r in results}) == 1


# ---- 鎖定後的每人金額 ----

def test_fee_uses_locked_headcount(client, make_invitation, world):
    """鎖定後人數固定；即使參加紀錄之後有變，每人金額仍用 locked_headcount（docs/03 per_person_fee）。"""
    inv = make_invitation(fee=1200)
    _join(client, inv["id"], 9)
    _settle(client, inv["id"])
    world.db.execute(text("DELETE FROM participations WHERE invitation_id = :i AND user_id = 9"), {"i": inv["id"]})
    world.db.commit()
    assert _settle(client, inv["id"]).json()["per_person_fee"] == 600


# ---- 併發：結算和報名同時 ----

def test_concurrent_settle_and_join(client, make_invitation, world):
    """手動結算和多人報名同時發生：鎖定人數等於最後真正的人數，結算之後的報名都回 INVITATION_CLOSED。"""
    inv = make_invitation(max_players=10)
    players = [world.player(f"t{i}", level_id=3) for i in range(6)]
    fns = [lambda: _settle(client, inv["id"])] + [lambda u=u: _join(client, inv["id"], u) for u in players]
    results = _race(fns)
    assert results[0].status_code == 200
    joined = sum(r.status_code == 200 for r in results[1:])
    assert all(r.status_code == 200 or r.json()["code"] == "INVITATION_CLOSED" for r in results[1:])
    count = world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i", i=inv["id"])
    assert count == 1 + joined
    assert results[0].json()["locked_headcount"] == count
