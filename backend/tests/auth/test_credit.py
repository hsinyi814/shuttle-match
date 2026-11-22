"""信譽分數與扣分紀錄 GET /me/credit（任務 7b；UC-09；docs/04 5.8；決議 12、18；ADR-08）。

penalties.list_penalties(db, user_id) 是成員 3 的方法，main 上的假版本參數不同（CLAUDE.local.md 工作流程第 5 條）：
這裡用 monkeypatch 換成照約定寫的假版本，直接讀測試資料庫；成員 3 的版本合併後拿掉 fake_list_penalties。
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.penalties import service as penalties_service
from tests.conftest import API, bearer, headers

CREDIT = f"{API}/me/credit"


def _fake_list_penalties(db, user_id):
    """約定的格式：points 帶正負號，依 created_at、id 由舊到新。"""
    rows = db.execute(text(
        "SELECT id, type, points, reason, invitation_id, reservation_id, created_at "
        "FROM penalties WHERE user_id = :u ORDER BY created_at, id"), {"u": user_id}).mappings()
    return [dict(r) for r in rows]


@pytest.fixture(autouse=True)
def calls(monkeypatch):
    seen = []

    def spy(db, user_id):
        seen.append(user_id)
        return _fake_list_penalties(db, user_id)

    monkeypatch.setattr(penalties_service, "list_penalties", spy)
    return seen


def _penalty(db, user_id, type_, points, reason=None, reservation_id=None, at=None):
    db.execute(text(
        "INSERT INTO penalties (user_id, type, points, reason, reservation_id, created_at) "
        "VALUES (:u, :t, :p, :r, :res, :at)"),
        {"u": user_id, "t": type_, "p": points, "r": reason, "res": reservation_id,
         "at": at or datetime.now(timezone.utc)})
    db.commit()


def _reservation(db, user_id=7) -> int:
    vid = db.scalar(text("INSERT INTO venues (owner_id, name, address, latitude, longitude) "
                         "VALUES (2, 'v', 'a', 25, 121) RETURNING id"))
    cid = db.scalar(text("INSERT INTO courts (venue_id, court_no) VALUES (:v, 'A1') RETURNING id"), {"v": vid})
    sid = db.scalar(text("INSERT INTO time_slots (court_id, slot_date, start_time, end_time, price) "
                         "VALUES (:c, '2026-11-20', '19:00', '21:00', 1200) RETURNING id"), {"c": cid})
    rid = db.scalar(text("INSERT INTO reservations (user_id, slot_id, total_fee) VALUES (:u, :s, 1200) RETURNING id"),
                    {"u": user_id, "s": sid})
    db.commit()
    return rid


def test_credit_matches_docs_example(client, db, calls):
    rid = _reservation(db)
    t0 = datetime(2026, 11, 19, 2, 0, tzinfo=timezone.utc)
    _penalty(db, 7, "late_cancel", -10, reservation_id=rid, at=t0)
    _penalty(db, 7, "admin_adjust", 5, reason="申訴成功", at=t0 + timedelta(days=2))
    db.execute(text("UPDATE users SET credit_score = 95 WHERE id = 7"))
    db.commit()

    r = client.get(CREDIT, headers=headers())
    assert r.status_code == 200
    data = r.json()
    assert data["credit_score"] == 95
    late_cancel, adjust = data["penalties"]
    assert set(late_cancel) == {"id", "type", "points", "reason", "invitation_id", "reservation_id", "created_at"}
    # docs/04 5.8：扣分為負數，只有 admin_adjust 有 reason
    assert (late_cancel["type"], late_cancel["points"], late_cancel["reason"]) == ("late_cancel", -10, None)
    assert (late_cancel["invitation_id"], late_cancel["reservation_id"]) == (None, rid)
    assert (adjust["type"], adjust["points"], adjust["reason"]) == ("admin_adjust", 5, "申訴成功")
    assert (adjust["invitation_id"], adjust["reservation_id"]) == (None, None)
    assert calls == [7]  # 用約定的簽名 list_penalties(db, user_id)


def test_credit_after_admin_adjust(client, monkeypatch):
    """和任務 7 串起來：管理員調整後，球友在 /me/credit 看到新分數與 admin_adjust 紀錄。"""
    from tests.auth.test_admin import _fake_adjust_credit

    monkeypatch.setattr(penalties_service, "adjust_credit", _fake_adjust_credit, raising=False)
    r = client.post(f"{API}/admin/users/7/credit-adjust", json={"delta": -15, "reason": "多次遲到"}, headers=headers("admin"))
    assert r.status_code == 200
    data = client.get(CREDIT, headers=headers()).json()
    assert data["credit_score"] == 85
    assert [(p["type"], p["points"], p["reason"]) for p in data["penalties"]] == [("admin_adjust", -15, "多次遲到")]


def test_credit_created_at_has_timezone(client, db):
    _penalty(db, 7, "admin_adjust", -3, reason="x", at=datetime(2026, 11, 21, 1, 0, tzinfo=timezone.utc))
    created_at = client.get(CREDIT, headers=headers()).json()["penalties"][0]["created_at"]
    assert datetime.fromisoformat(created_at.replace("Z", "+00:00")) == datetime(2026, 11, 21, 1, 0, tzinfo=timezone.utc)


def test_credit_empty(client):
    r = client.get(CREDIT, headers=headers())
    assert r.json() == {"credit_score": 100, "penalties": []}


def test_credit_only_own_records(client, db):
    _penalty(db, 7, "admin_adjust", 1, reason="Ann")
    _penalty(db, 9, "admin_adjust", -2, reason="Bob")
    ann = client.get(CREDIT, headers=headers()).json()["penalties"]
    bob = client.get(CREDIT, headers=bearer(9)).json()["penalties"]
    assert [p["reason"] for p in ann] == ["Ann"] and [p["reason"] for p in bob] == ["Bob"]


def test_credit_order_old_to_new(client, db):
    base = datetime(2026, 11, 1, tzinfo=timezone.utc)
    _penalty(db, 7, "admin_adjust", 3, reason="second", at=base + timedelta(days=1))
    _penalty(db, 7, "admin_adjust", 2, reason="first", at=base)
    assert [p["reason"] for p in client.get(CREDIT, headers=headers()).json()["penalties"]] == ["first", "second"]


def test_credit_score_from_database(client, db):
    db.execute(text("UPDATE users SET credit_score = 42 WHERE id = 9"))
    db.commit()
    assert client.get(CREDIT, headers=bearer(9)).json()["credit_score"] == 42


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_credit_player_only(client, role):
    r = client.get(CREDIT, headers=headers(role))
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


def test_credit_requires_login(client):
    assert client.get(CREDIT).status_code == 401
