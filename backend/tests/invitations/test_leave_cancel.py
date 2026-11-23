"""退出與取消邀約單（任務 4；UC-07；docs/03 leave、cancel；docs/04 4.4、5.5；決議 2、7；NFR-03、NFR-04）。"""
import threading
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import API, bearer, headers
from tests.invitations.conftest import invitation_body

INV = f"{API}/invitations"


def _join(client, inv_id, user_id=9):
    return client.post(f"{INV}/{inv_id}/join", headers=bearer(user_id))


def _leave(client, inv_id, user_id=9):
    return client.delete(f"{INV}/{inv_id}/join", headers=bearer(user_id))


def _cancel(client, inv_id, user_id=7):
    return client.post(f"{INV}/{inv_id}/cancel", headers=bearer(user_id))


def _count(world, inv_id):
    return world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i", i=inv_id)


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


# ---- DELETE /invitations/{id}/join ----

def test_leave(client, make_invitation, world):
    inv = make_invitation(fee=1200)
    _join(client, inv["id"], 9)
    r = _leave(client, inv["id"], 9)
    assert r.status_code == 204 and r.content == b""
    assert _count(world, inv["id"]) == 1
    assert world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i AND user_id = 9", i=inv["id"]) == 0


def test_leave_then_join_again(client, make_invitation):
    """退出後人數與金額跟著變，之後還能再報名。"""
    inv = make_invitation(fee=1200)
    assert _join(client, inv["id"], 9).json()["per_person_fee"] == 600
    _leave(client, inv["id"], 9)
    r = _join(client, inv["id"], 9)
    assert r.status_code == 200 and r.json()["current_count"] == 2 and r.json()["per_person_fee"] == 600


def test_leave_frees_seat_when_full(client, make_invitation, world):
    inv = make_invitation(max_players=2)
    _join(client, inv["id"], 9)
    eve = world.player("eve", level_id=3)
    assert _join(client, inv["id"], eve).json()["code"] == "INVITATION_FULL"
    _leave(client, inv["id"], 9)
    assert _join(client, inv["id"], eve).status_code == 200


def test_leave_not_joined_is_noop(client, make_invitation, world):
    inv = make_invitation()
    r = _leave(client, inv["id"], 9)
    assert r.status_code == 204
    assert _count(world, inv["id"]) == 1


def test_host_cannot_leave(client, make_invitation, world):
    inv = make_invitation(host_id=7)
    r = _leave(client, inv["id"], 7)
    assert r.status_code == 409 and r.json()["code"] == "HOST_CANNOT_LEAVE"
    assert _count(world, inv["id"]) == 1


@pytest.mark.parametrize("cols", [{"status": "locked"}, {"status": "completed"}, {"status": "cancelled"}, "past_settle_at"])
def test_leave_when_not_open(client, make_invitation, world, cols):
    """鎖定、完成、取消，或已過 settle_at 但排程還沒跑（決議 2），都回 INVITATION_LOCKED。"""
    inv = make_invitation()
    _join(client, inv["id"], 9)
    if cols == "past_settle_at":
        cols = {"settle_at": datetime.now(timezone.utc) - timedelta(seconds=1)}
    world.set_invitation(inv["id"], **cols)
    r = _leave(client, inv["id"], 9)
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_LOCKED"
    assert _count(world, inv["id"]) == 2


def test_leave_locked_checked_before_host(client, make_invitation, world):
    """docs/03 leave：先檢查開放，再檢查發起人。"""
    inv = make_invitation()
    world.set_invitation(inv["id"], status="locked")
    assert _leave(client, inv["id"], 7).json()["code"] == "INVITATION_LOCKED"


def test_leave_not_found(client):
    r = _leave(client, 999)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_leave_player_only(client, make_invitation, role):
    inv = make_invitation()
    assert client.delete(f"{INV}/{inv['id']}/join", headers=headers(role)).status_code == 403


# ---- POST /invitations/{id}/cancel ----

def test_cancel(client, make_invitation, world):
    inv = make_invitation(fee=1200)
    _join(client, inv["id"], 9)
    r = _cancel(client, inv["id"])
    assert r.status_code == 200
    data = r.json()
    # 回摘要物件，格式同 5.4
    assert data["id"] == inv["id"] and data["status"] == "cancelled"
    assert data["current_count"] == 2 and data["per_person_fee"] == 600
    assert data["settle_at"] == inv["settle_at"] and data["host"] == {"nickname": "Ann"}
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    # 預約保留在發起人名下
    assert world.scalar("SELECT status FROM reservations WHERE id = :r", r=rid) == "active"
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=inv["id"]) == "cancelled"


def test_cancelled_invitation_blocks_join_and_recreate(client, make_invitation, world):
    inv = make_invitation()
    _cancel(client, inv["id"])
    assert _join(client, inv["id"], 9).json()["code"] == "INVITATION_CLOSED"
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.json()["code"] == "INVITATION_EXISTS"  # 決議 7


def test_cancel_by_participant_forbidden(client, make_invitation, world):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    r = _cancel(client, inv["id"], 9)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=inv["id"]) == "open"


def test_cancel_by_stranger_forbidden(client, make_invitation):
    inv = make_invitation()
    assert _cancel(client, inv["id"], 9).json()["code"] == "FORBIDDEN"


@pytest.mark.parametrize("cols", [{"status": "locked"}, {"status": "completed"}, {"status": "cancelled"}, "past_settle_at"])
def test_cancel_when_not_open(client, make_invitation, world, cols):
    inv = make_invitation()
    if cols == "past_settle_at":
        cols = {"settle_at": datetime.now(timezone.utc) - timedelta(seconds=1)}
    world.set_invitation(inv["id"], **cols)
    r = _cancel(client, inv["id"])
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_LOCKED"


def test_cancel_forbidden_checked_before_locked(client, make_invitation, world):
    """docs/03 cancel：先檢查是不是發起人，再檢查開放。"""
    inv = make_invitation()
    world.set_invitation(inv["id"], status="locked")
    assert _cancel(client, inv["id"], 9).json()["code"] == "FORBIDDEN"


def test_cancel_twice(client, make_invitation):
    inv = make_invitation()
    assert _cancel(client, inv["id"]).status_code == 200
    assert _cancel(client, inv["id"]).json()["code"] == "INVITATION_LOCKED"


def test_cancel_exactly_at_settle_at(client, make_invitation, now_override):
    inv = make_invitation()
    settle_at = datetime.fromisoformat(inv["settle_at"]).astimezone(timezone.utc)
    now_override(settle_at)
    assert _cancel(client, inv["id"]).json()["code"] == "INVITATION_LOCKED"
    now_override(settle_at - timedelta(seconds=1))
    assert _cancel(client, inv["id"]).status_code == 200


def test_cancel_not_found(client):
    r = _cancel(client, 999)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_cancel_player_only(client, make_invitation, role):
    inv = make_invitation()
    assert client.post(f"{INV}/{inv['id']}/cancel", headers=headers(role)).status_code == 403


# ---- 併發（NFR-03、NFR-04） ----

def test_concurrent_leave_and_join_never_exceeds_limit(client, make_invitation, world):
    """已滿的單，一人退出的同時多人搶位：最後人數不超過上限，且只有 1 人搶到。"""
    inv = make_invitation(max_players=3)
    _join(client, inv["id"], 9)
    cat = world.player("cat", level_id=3)
    _join(client, inv["id"], cat)
    others = [world.player(f"r{i}", level_id=3) for i in range(6)]
    fns = [lambda: _leave(client, inv["id"], 9)] + [lambda u=u: _join(client, inv["id"], u) for u in others]
    results = _race(fns)
    assert results[0].status_code == 204
    joined = sum(r.status_code == 200 for r in results[1:])
    assert joined <= 1
    assert _count(world, inv["id"]) == 2 + joined <= 3


def test_concurrent_cancel_only_once(client, make_invitation):
    inv = make_invitation()
    results = _race([lambda: _cancel(client, inv["id"]) for _ in range(5)])
    assert sorted(r.status_code for r in results) == [200] + [409] * 4


def test_concurrent_cancel_and_join(client, make_invitation, world):
    """取消和報名同時：報名成功的話一定發生在取消之前；取消之後的報名一律 INVITATION_CLOSED。"""
    inv = make_invitation()
    players = [world.player(f"s{i}", level_id=3) for i in range(5)]
    fns = [lambda: _cancel(client, inv["id"])] + [lambda u=u: _join(client, inv["id"], u) for u in players]
    results = _race(fns)
    assert results[0].status_code == 200
    assert all(r.status_code == 200 or r.json()["code"] == "INVITATION_CLOSED" for r in results[1:])
    joined = sum(r.status_code == 200 for r in results[1:])
    assert results[0].json()["current_count"] == 1 + joined


# 結算正在進行（另一個交易鎖住邀約單、改成 locked 但還沒提交）時退出或取消：
# 要等結算提交後重讀狀態，回 INVITATION_LOCKED；不能先讀到舊的 open 就繼續做，把鎖定的單改掉
@pytest.mark.parametrize("action", ["leave", "cancel"])
def test_leave_and_cancel_wait_for_settle_in_progress(session_factory, make_invitation, client, world, action):
    from app.deps import CurrentUser
    from app.errors import AppError
    from app.invitations import service as inv_service
    from app.invitations.models import Invitation

    inv = make_invitation()
    _join(client, inv["id"], 9)
    holder = session_factory()
    try:
        locked = holder.get(Invitation, inv["id"], with_for_update=True)
        locked.status, locked.locked_headcount = "locked", 2
        holder.flush()
        done = threading.Event()
        errors = []

        def run():
            try:
                with session_factory() as s:
                    now = datetime.now(timezone.utc)
                    if action == "leave":
                        inv_service.leave(s, CurrentUser(id=9, nickname="Bob", role="player"), inv["id"], now)
                    else:
                        inv_service.cancel(s, CurrentUser(id=7, nickname="Ann", role="player"), inv["id"], now)
            except AppError as exc:
                errors.append(exc.code)
            done.set()

        t = threading.Thread(target=run)
        t.start()
        assert not done.wait(0.5)  # 被鎖擋住，排隊等結算
        holder.commit()
        t.join(5)
        assert errors == ["INVITATION_LOCKED"]
    finally:
        holder.close()
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=inv["id"]) == "locked"
    assert _count(world, inv["id"]) == 2
