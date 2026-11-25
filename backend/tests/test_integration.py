"""跨模組整合測試（成員 4；文件 E 的核心案例）。

全部走 API、用真的 JWT，接成員 3 的 venues、reservations、penalties 真實作，不用 monkeypatch 假版本。
種子使用者見 tests/conftest.py：admin＝1、venue_owner＝2、Ann＝7（中階）、Bob＝9（初階）。
"""
import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app.invitations.router import get_now
from app.main import app
from tests.conftest import API, PASSWORD, bearer, headers

TPE = ZoneInfo("Asia/Taipei")
PRICE = 1000
ANN, BOB = 7, 9


@pytest.fixture
def now_at():
    """把 invitations 的 get_now 換成指定時間（UTC）。"""
    def set_now(dt: datetime):
        app.dependency_overrides[get_now] = lambda: dt.astimezone(timezone.utc)

    yield set_now
    app.dependency_overrides.pop(get_now, None)


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _open_slot(client, days: int = 3) -> tuple[int, datetime]:
    """球場方上架球場、場地與一個時段，回傳（slot_id, 開打時間）。"""
    owner = headers("venue_owner")
    venue = _ok(client.post(f"{API}/venues", headers=owner, json={
        "name": "整合測試羽球館", "address": "桃園市中壢區", "latitude": 24.9651, "longitude": 121.191,
    }), 201)
    court = _ok(client.post(f"{API}/venues/{venue['id']}/courts", headers=owner, json={"court_no": "A1"}), 201)
    day: date = (datetime.now(TPE) + timedelta(days=days)).date()
    slot = _ok(client.post(f"{API}/courts/{court['id']}/slots", headers=owner, json={
        "date": day.isoformat(), "start_time": "19:00", "end_time": "21:00", "price": PRICE,
    }), 201)
    return slot["id"], datetime.combine(day, time(19, 0), tzinfo=TPE)


def _book_and_invite(client, max_players: int = 4) -> tuple[dict, dict, datetime]:
    slot_id, start = _open_slot(client)
    reservation = _ok(client.post(f"{API}/reservations", headers=headers(), json={"slot_id": slot_id}), 201)
    assert reservation["total_fee"] == PRICE
    invitation = _ok(client.post(f"{API}/invitations", headers=headers(), json={
        "reservation_id": reservation["id"], "title": "週五晚上打球", "max_players": max_players,
        "min_level_id": 1, "max_level_id": 5,
    }), 201)
    return reservation, invitation, start


def _register_and_login(client, account: str, level_id: int) -> tuple[int, dict]:
    user = _ok(client.post(f"{API}/auth/register", json={
        "account": account, "password": PASSWORD, "nickname": account.title(), "role": "player", "level_id": level_id,
    }), 201)
    token = _ok(client.post(f"{API}/auth/login", json={"account": account, "password": PASSWORD}))["access_token"]
    return user["id"], {"Authorization": f"Bearer {token}"}


# ---- 清單第九節第 3 點：跨模組流程 ----

def test_full_flow_book_invite_join_settle_attend_credit(client, now_at):
    # 1. 預約與發起（venues、reservations、invitations）
    reservation, inv, start = _book_and_invite(client)
    assert inv["current_count"] == 1 and inv["per_person_fee"] == PRICE

    # 2. 新球友註冊、登入、報名；Bob 也報名（auth、penalties.ensure_can_book、invitations）
    cat_id, cat = _register_and_login(client, "cat", level_id=3)
    _ok(client.post(f"{API}/invitations/{inv['id']}/join", headers=cat))
    joined = _ok(client.post(f"{API}/invitations/{inv['id']}/join", headers=bearer(BOB)))
    assert joined["current_count"] == 3

    # 預約回應帶 invitation_id（reservations 呼叫 invitations.invitation_id_for_reservation）
    mine = _ok(client.get(f"{API}/reservations/{reservation['id']}", headers=headers()))
    assert mine["invitation_id"] == inv["id"]

    # 3. 管理員手動結算：鎖定 3 人，每人無條件進位
    settled = _ok(client.post(f"{API}/admin/invitations/{inv['id']}/settle", headers=headers("admin")))
    assert settled["status"] == "locked" and settled["locked_headcount"] == 3
    assert settled["per_person_fee"] == math.ceil(PRICE / 3)
    assert client.post(f"{API}/invitations/{inv['id']}/join", headers=headers("player")).status_code == 409

    # 4. 開打後確認出席：Cat 到、Bob 爽約（penalties.apply_penalty → auth.apply_credit_change）
    now_at(start + timedelta(hours=3))
    marks = {"marks": [{"user_id": cat_id, "result": "attended"}, {"user_id": BOB, "result": "no_show"}]}
    result = _ok(client.post(f"{API}/invitations/{inv['id']}/attendance", headers=headers(), json=marks))
    assert result == {"status": "completed",
                      "penalties": [{"user_id": BOB, "type": "participant_no_show", "points": 10}]}

    # 5. Bob 的信譽紀錄（auth → penalties.list_penalties）
    credit = _ok(client.get(f"{API}/me/credit", headers=bearer(BOB)))
    assert credit["credit_score"] == 90
    assert [(p["type"], p["points"], p["invitation_id"]) for p in credit["penalties"]] == \
        [("participant_no_show", -10, inv["id"])]

    # 6. 重複送出不重複扣分
    again = client.post(f"{API}/invitations/{inv['id']}/attendance", headers=headers(), json=marks)
    assert again.status_code == 409 and again.json()["code"] == "ALREADY_CONFIRMED"
    assert _ok(client.get(f"{API}/me/credit", headers=bearer(BOB)))["credit_score"] == 90

    # 7. 管理員調整信譽（auth → penalties.adjust_credit → auth.apply_credit_change）
    user = _ok(client.post(f"{API}/admin/users/{BOB}/credit-adjust", headers=headers("admin"),
                           json={"delta": 5, "reason": "申訴成功"}))
    assert user["credit_score"] == 95
    credit = _ok(client.get(f"{API}/me/credit", headers=bearer(BOB)))
    assert credit["credit_score"] == 95
    # 由舊到新（決議 23）：先爽約、後調整
    assert [(p["type"], p["points"], p["reason"]) for p in credit["penalties"]] == \
        [("participant_no_show", -10, None), ("admin_adjust", 5, "申訴成功")]


def test_low_credit_cannot_join_after_penalties(client, db):
    """信譽低於門檻不可報名（penalties.ensure_can_book 讀 auth.get_credit_score）。"""
    _, inv, _ = _book_and_invite(client)
    db.execute(text("UPDATE users SET credit_score = 59 WHERE id = :u"), {"u": BOB})
    db.commit()
    r = client.post(f"{API}/invitations/{inv['id']}/join", headers=bearer(BOB))
    assert r.status_code == 403 and r.json()["code"] == "CREDIT_TOO_LOW"


# ---- 清單第九節第 4 點：取消預約連動邀約單（BR-12；決議 2、3） ----
# 開放中的邀約單同步取消、已過 settle_at 被擋下，由成員 3 的 #56 涵蓋
# （tests/reservations/test_reservations.py 的 test_cancel_cancels_real_open_invitation、
#  test_cancel_blocked_by_real_invitation_past_settle_at），這裡只測已鎖定與已完成。

def _invitation_status(db, inv_id: int) -> str:
    db.rollback()
    return db.scalar(text("SELECT status FROM invitations WHERE id = :i"), {"i": inv_id})


def _reservation_status(db, rid: int) -> str:
    db.rollback()
    return db.scalar(text("SELECT status FROM reservations WHERE id = :r"), {"r": rid})


@pytest.mark.parametrize("state", ["locked", "completed"])
def test_cancel_reservation_blocked_by_invitation(client, db, state):
    reservation, inv, _ = _book_and_invite(client)
    db.execute(text("UPDATE invitations SET status = :s, locked_headcount = 1, locked_at = now() WHERE id = :i"),
               {"s": state, "i": inv["id"]})
    db.commit()
    before = _invitation_status(db, inv["id"])

    r = client.delete(f"{API}/reservations/{reservation['id']}", headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "RESERVATION_HAS_LOCKED_INVITATION"
    # 整筆回滾：預約、邀約單都沒變
    assert _reservation_status(db, reservation["id"]) == "active"
    assert _invitation_status(db, inv["id"]) == before
