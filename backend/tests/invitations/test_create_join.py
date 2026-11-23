"""發起與報名（任務 3；UC-06、UC-07；docs/03 第 4 章；docs/04 5.4、5.5；決議 1、2、5、6、7；NFR-03）。"""
import ast
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text

from app.errors import AppError
from app.invitations import service as inv_service
from tests.conftest import API, bearer, headers
from tests.invitations.conftest import TPE, invitation_body

INV = f"{API}/invitations"


def _join(client, inv_id, user_id=9):
    return client.post(f"{INV}/{inv_id}/join", headers=bearer(user_id))


# ---- POST /invitations ----

def test_create_matches_docs_example(client, world, member3_calls):
    start = (datetime.now(TPE) + timedelta(days=5)).replace(hour=19, minute=0, second=0, microsecond=0)
    rid = world.reservation(user_id=7, start=start, fee=1200)
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.status_code == 201
    data = r.json()
    assert set(data) == {
        "id", "title", "status", "venue", "court_no", "slot", "max_players", "current_count",
        "min_level", "max_level", "settle_at", "total_fee", "per_person_fee", "host",
    }
    assert data["title"] == "週五晚間零打" and data["status"] == "open"
    assert data["venue"] == {"id": world.venue_id, "name": "示範羽球館"} and data["court_no"] == "A1"
    assert data["slot"] == {"date": start.date().isoformat(), "start_time": "19:00", "end_time": "21:00"}
    assert data["max_players"] == 8 and data["current_count"] == 1
    assert data["min_level"] == {"id": 2, "name": "初階"} and data["max_level"] == {"id": 4, "name": "中高階"}
    # 結算時間＝開打前 2 小時，台北時間 +08:00
    assert data["settle_at"] == f"{start.date().isoformat()}T17:00:00+08:00"
    assert data["total_fee"] == 1200 and data["per_person_fee"] == 1200
    assert data["host"] == {"nickname": "Ann"}
    # 呼叫成員 3 的方法用約定的簽名
    assert ("lock_active_for_host", (7, rid)) in member3_calls


def test_create_adds_host_participation(client, world, make_invitation):
    inv = make_invitation()
    rows = world.db.execute(text("SELECT user_id, attend_status, pay_status FROM participations WHERE invitation_id = :i"),
                            {"i": inv["id"]}).all()
    assert [tuple(r) for r in rows] == [(7, "registered", "unpaid")]


def test_create_does_not_check_credit(client, world, member3_calls):
    """docs/03 create_invitation、docs/04 5.4 都沒有信譽檢查。"""
    world.set_user(7, credit_score=10)
    rid = world.reservation()
    assert client.post(INV, json=invitation_body(rid), headers=headers()).status_code == 201
    assert not any(name == "ensure_can_book" for name, _ in member3_calls)


def test_create_not_my_reservation(client, world):
    rid = world.reservation(user_id=9)
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


def test_create_reservation_not_found(client):
    r = client.post(INV, json=invitation_body(999), headers=headers())
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_create_reservation_not_active(client, world):
    rid = world.reservation(status="cancelled")
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "RESERVATION_NOT_ACTIVE"


def test_create_twice(client, world):
    rid = world.reservation()
    assert client.post(INV, json=invitation_body(rid), headers=headers()).status_code == 201
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_EXISTS"


def test_create_after_cancelled_invitation(client, world, make_invitation):
    """取消後仍佔用唯一約束，同一筆預約不能再發起（決議 7）。"""
    rid = world.reservation()
    inv = client.post(INV, json=invitation_body(rid), headers=headers()).json()
    world.set_invitation(inv["id"], status="cancelled")
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.json()["code"] == "INVITATION_EXISTS"


def test_create_unique_constraint_is_last_defense(client, world, monkeypatch):
    rid = world.reservation()
    client.post(INV, json=invitation_body(rid), headers=headers())
    monkeypatch.setattr(inv_service, "_invitation_exists", lambda db, reservation_id: False)
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_EXISTS"


@pytest.mark.parametrize("hours_before_start, ok", [(2, False), (1, False), (2.01, True)])
def test_create_too_late(client, world, now_override, hours_before_start, ok):
    """開打前 2 小時（含）之後不能發起。"""
    start = (datetime.now(TPE) + timedelta(days=3)).replace(hour=19, minute=0, second=0, microsecond=0)
    rid = world.reservation(start=start)
    now_override((start - timedelta(hours=hours_before_start)).astimezone(timezone.utc))
    r = client.post(INV, json=invitation_body(rid), headers=headers())
    if ok:
        assert r.status_code == 201
    else:
        assert r.status_code == 409 and r.json()["code"] == "INVITATION_TOO_LATE"


@pytest.mark.parametrize(
    "over, field",
    [
        ({"min_level_id": 4, "max_level_id": 2}, "min_level_id"),
        ({"min_level_id": 99}, "min_level_id"),
        ({"max_level_id": 99}, "max_level_id"),
    ],
)
def test_create_level_range_invalid(client, world, over, field):
    rid = world.reservation()
    r = client.post(INV, json=invitation_body(rid, **over), headers=headers())
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert r.json()["details"]["fields"][0]["field"] == field
    assert world.scalar("SELECT count(*) FROM invitations") == 0


def test_create_level_range_uses_sort_order(client, world):
    """分級範圍用 sort_order 比，不是 id（決議 5）：把 2 級排到 4 級後面，2→4 就變成下限高於上限。"""
    world.db.execute(text("UPDATE levels SET sort_order = 20 WHERE id = 2"))
    world.db.commit()
    rid = world.reservation()
    assert client.post(INV, json=invitation_body(rid), headers=headers()).status_code == 422
    rid2 = world.reservation()
    assert client.post(INV, json=invitation_body(rid2, min_level_id=4, max_level_id=2), headers=headers()).status_code == 201


@pytest.mark.parametrize("over", [{"max_players": 1}, {"max_players": 21}, {"title": ""}, {"title": "t" * 51}])
def test_create_field_validation(client, world, over):
    rid = world.reservation()
    assert client.post(INV, json=invitation_body(rid, **over), headers=headers()).status_code == 422


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_create_player_only(client, world, role):
    rid = world.reservation()
    assert client.post(INV, json=invitation_body(rid), headers=headers(role)).status_code == 403


def test_concurrent_create_same_reservation(client, world):
    rid = world.reservation()
    n = 5
    barrier = threading.Barrier(n)
    codes = []
    lock = threading.Lock()

    def worker():
        barrier.wait()
        r = client.post(INV, json=invitation_body(rid), headers=headers())
        with lock:
            codes.append(r.status_code)

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201] + [409] * (n - 1)
    assert world.scalar("SELECT count(*) FROM invitations WHERE reservation_id = :r", r=rid) == 1


# ---- POST /invitations/{id}/join ----

def test_join_matches_docs_example(client, make_invitation, world):
    inv = make_invitation(fee=1200)
    world.player("cat", level_id=3)  # 先讓人數變 3
    _join(client, inv["id"], 9)
    cat = world.scalar("SELECT id FROM users WHERE account = 'cat'")
    r = _join(client, inv["id"], cat)
    assert r.status_code == 200
    assert r.json() == {"id": inv["id"], "current_count": 3, "per_person_fee": 400, "my_status": "joined"}
    dan = world.player("dan", level_id=2)
    r = _join(client, inv["id"], dan)
    assert r.json() == {"id": inv["id"], "current_count": 4, "per_person_fee": 300, "my_status": "joined"}


@pytest.mark.parametrize("fee, n, expected", [(1200, 3, 400), (1000, 3, 334), (1200, 1, 1200), (999, 2, 500)])
def test_per_person_fee_rounds_up(fee, n, expected):
    """每人應付 = ceil(總費用 ÷ 人數)，人數含發起人（BR-07）。"""
    assert inv_service.per_person_fee(fee, n) == expected


def test_join_fee_rounds_up(client, make_invitation):
    inv = make_invitation(fee=1000)
    r = _join(client, inv["id"], 9)
    assert r.json()["per_person_fee"] == 500
    # 3 人時 1000 / 3 → 334（BR-07）
    from tests.invitations.conftest import World  # noqa: F401
    assert inv_service.per_person_fee(1000, 3) == 334


def test_join_writes_participation(client, make_invitation, world):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    assert world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i AND user_id = 9", i=inv["id"]) == 1


def test_join_credit_too_low(client, make_invitation, world, member3_calls):
    inv = make_invitation()
    world.set_user(9, credit_score=59)
    r = _join(client, inv["id"], 9)
    assert r.status_code == 403 and r.json()["code"] == "CREDIT_TOO_LOW"
    assert ("ensure_can_book", (9,)) in member3_calls


def test_join_not_found(client):
    r = _join(client, 999)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("status", ["locked", "completed", "cancelled"])
def test_join_not_open(client, make_invitation, world, status):
    inv = make_invitation()
    world.set_invitation(inv["id"], status=status)
    r = _join(client, inv["id"])
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_CLOSED"


def test_join_after_settle_at_before_scheduler(client, make_invitation, world):
    """過了 settle_at、排程還沒跑（status 仍是 open），視同鎖定（決議 2）。"""
    inv = make_invitation()
    world.set_invitation(inv["id"], settle_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    r = _join(client, inv["id"])
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_CLOSED"


def test_join_exactly_at_settle_at(client, make_invitation, now_override):
    inv = make_invitation()
    settle_at = datetime.fromisoformat(inv["settle_at"])
    now_override(settle_at.astimezone(timezone.utc))
    assert _join(client, inv["id"]).json()["code"] == "INVITATION_CLOSED"
    now_override((settle_at - timedelta(seconds=1)).astimezone(timezone.utc))
    assert _join(client, inv["id"]).status_code == 200


def test_join_twice(client, make_invitation):
    inv = make_invitation()
    _join(client, inv["id"])
    r = _join(client, inv["id"])
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_JOINED"


def test_host_join_own_invitation(client, make_invitation):
    inv = make_invitation(host_id=7)
    r = _join(client, inv["id"], 7)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_JOINED"


def test_join_full(client, make_invitation, world):
    inv = make_invitation(max_players=2)
    assert _join(client, inv["id"], 9).status_code == 200
    eve = world.player("eve", level_id=3)
    r = _join(client, inv["id"], eve)
    assert r.status_code == 409 and r.json()["code"] == "INVITATION_FULL"


def test_join_no_self_rating(client, make_invitation, world):
    inv = make_invitation()
    world.set_user(9, level_id=None)
    r = _join(client, inv["id"], 9)
    assert r.status_code == 403 and r.json()["code"] == "LEVEL_NOT_ALLOWED"


@pytest.mark.parametrize("level_id, ok", [(1, False), (2, True), (3, True), (4, True), (5, False)])
def test_join_level_range(client, make_invitation, world, level_id, ok):
    inv = make_invitation(min_level_id=2, max_level_id=4)
    world.set_user(9, level_id=level_id)
    r = _join(client, inv["id"], 9)
    assert (r.status_code == 200) if ok else (r.json()["code"] == "LEVEL_NOT_ALLOWED")


def test_join_level_uses_sort_order_not_id(client, make_invitation, world):
    """管理員新增一個排在 2、3 之間的分級（id 6），它在 2～4 的範圍內（決議 5）。"""
    world.db.execute(text("UPDATE levels SET sort_order = sort_order * 10"))
    world.db.execute(text("INSERT INTO levels (id, name, sort_order) VALUES (6, '初中階', 25)"))
    world.db.commit()
    inv = make_invitation(min_level_id=2, max_level_id=4)
    world.set_user(9, level_id=6)
    assert _join(client, inv["id"], 9).status_code == 200


# 決議 1：同時有好幾個問題時，回排在最前面的那一個
def test_join_order_credit_before_closed(client, make_invitation, world):
    inv = make_invitation()
    world.set_invitation(inv["id"], status="locked")
    world.set_user(9, credit_score=0)
    assert _join(client, inv["id"], 9).json()["code"] == "CREDIT_TOO_LOW"


def test_join_order_credit_before_not_found(client, world):
    world.set_user(9, credit_score=0)
    assert _join(client, 999, 9).json()["code"] == "CREDIT_TOO_LOW"


def test_join_order_closed_before_joined(client, make_invitation, world):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    world.set_invitation(inv["id"], status="locked")
    assert _join(client, inv["id"], 9).json()["code"] == "INVITATION_CLOSED"


def test_join_order_joined_before_full_and_level(client, make_invitation, world):
    """已報名的人不會因為額滿或改過分級，收到誤導的 INVITATION_FULL、LEVEL_NOT_ALLOWED。"""
    inv = make_invitation(max_players=2)
    _join(client, inv["id"], 9)
    world.set_user(9, level_id=5)
    assert _join(client, inv["id"], 9).json()["code"] == "ALREADY_JOINED"


def test_join_order_full_before_level(client, make_invitation, world):
    inv = make_invitation(max_players=2)
    _join(client, inv["id"], 9)
    out_of_range = world.player("low", level_id=1)
    assert _join(client, inv["id"], out_of_range).json()["code"] == "INVITATION_FULL"


def test_join_unique_constraint_is_last_defense(client, make_invitation, monkeypatch):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    monkeypatch.setattr(inv_service, "_has_joined", lambda db, i, u: False)
    r = _join(client, inv["id"], 9)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_JOINED"


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_join_player_only(client, make_invitation, role):
    inv = make_invitation()
    assert client.post(f"{INV}/{inv['id']}/join", headers=headers(role)).status_code == 403


# ---- 併發（NFR-03） ----

def _race(fn, n):
    barrier = threading.Barrier(n)
    results = [None] * n

    def worker(i):
        barrier.wait()
        results[i] = fn(i)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_join_last_seat(client, make_invitation, world):
    """只剩 1 個名額，8 個人同時報名，只成功 1 筆，其他回 INVITATION_FULL。"""
    inv = make_invitation(max_players=3)
    _join(client, inv["id"], 9)  # 發起人 + Bob = 2，剩 1 位
    players = [world.player(f"p{i}", level_id=3) for i in range(8)]
    results = _race(lambda i: _join(client, inv["id"], players[i]), len(players))
    codes = sorted(r.status_code for r in results)
    assert codes == [200] + [409] * 7
    assert {r.json()["code"] for r in results if r.status_code == 409} == {"INVITATION_FULL"}
    assert world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i", i=inv["id"]) == 3


def test_concurrent_join_many_seats(client, make_invitation, world):
    """10 個人搶 5 個名額，剛好 5 人成功，人數不超過上限。"""
    inv = make_invitation(max_players=6)
    players = [world.player(f"q{i}", level_id=3) for i in range(10)]
    results = _race(lambda i: _join(client, inv["id"], players[i]), len(players))
    assert sum(r.status_code == 200 for r in results) == 5
    assert sorted(r.json()["current_count"] for r in results if r.status_code == 200) == [2, 3, 4, 5, 6]
    assert world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i", i=inv["id"]) == 6


def test_concurrent_join_same_user(client, make_invitation, world):
    inv = make_invitation()
    results = _race(lambda i: _join(client, inv["id"], 9), 5)
    assert sorted(r.status_code for r in results) == [200] + [409] * 4
    assert world.scalar("SELECT count(*) FROM participations WHERE invitation_id = :i AND user_id = 9", i=inv["id"]) == 1


# ---- 給成員 3 的方法 ----

def test_cancel_for_reservation_open(world, make_invitation, db):
    inv = make_invitation()
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    inv_service.cancel_for_reservation(db, rid, datetime.now(timezone.utc))
    db.commit()
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=inv["id"]) == "cancelled"


def test_cancel_for_reservation_does_not_commit(world, make_invitation, db):
    inv = make_invitation()
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    inv_service.cancel_for_reservation(db, rid, datetime.now(timezone.utc))
    db.rollback()  # 呼叫端的交易失敗時一起回滾
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=inv["id"]) == "open"


def test_cancel_for_reservation_without_invitation(world, db):
    rid = world.reservation()
    inv_service.cancel_for_reservation(db, rid, datetime.now(timezone.utc))  # 不做事、不出錯


def test_cancel_for_reservation_already_cancelled(world, make_invitation, db):
    inv = make_invitation()
    world.set_invitation(inv["id"], status="cancelled")
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    inv_service.cancel_for_reservation(db, rid, datetime.now(timezone.utc))


@pytest.mark.parametrize("cols", [{"status": "locked"}, {"status": "completed"}, "past_settle_at"])
def test_cancel_for_reservation_locked(world, make_invitation, db, cols):
    """鎖定、完成、或已過 settle_at 的單，預約不能取消（決議 2、3）。"""
    inv = make_invitation()
    if cols == "past_settle_at":
        cols = {"settle_at": datetime.now(timezone.utc) - timedelta(minutes=1)}
    world.set_invitation(inv["id"], **cols)
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    with pytest.raises(AppError) as e:
        inv_service.cancel_for_reservation(db, rid, datetime.now(timezone.utc))
    assert e.value.code == "RESERVATION_HAS_LOCKED_INVITATION"


def test_invitation_id_for_reservation(world, make_invitation, db):
    inv = make_invitation()
    rid = world.scalar("SELECT reservation_id FROM invitations WHERE id = :i", i=inv["id"])
    assert inv_service.invitation_id_for_reservation(db, rid) == inv["id"]
    world.set_invitation(inv["id"], status="cancelled")
    assert inv_service.invitation_id_for_reservation(db, rid) == inv["id"]  # 已取消的也回（決議 7）
    assert inv_service.invitation_id_for_reservation(db, world.reservation()) is None


# ---- 模組邊界（ADR-07） ----

def test_reservations_imported_inside_functions_only():
    """invitations/service.py 的最上層不 import reservations，避免和 reservations 互相 import。"""
    path = Path(inv_service.__file__)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    names = []
    for n in top:
        if isinstance(n, ast.ImportFrom):
            names.append(n.module or "")
            names += [f"{n.module}.{a.name}" for a in n.names]
        else:
            names += [a.name for a in n.names]
    assert not any(name.startswith("app.reservations") for name in names)
    # 也不讀別人的表
    src = path.read_text(encoding="utf-8")
    for model in ("Reservation", "TimeSlot", "Court", "Venue", "User", "Level"):
        assert f"import {model}" not in src and f", {model}" not in src
