"""確認出席與參加者付款狀態（任務 6；UC-08；docs/03 confirm_attendance；docs/04 5.6；決議 4、12；BR-09、BR-11；NFR-04）。"""
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.main import app
from tests.conftest import API, bearer, headers
from tests.invitations.conftest import TPE

INV = f"{API}/invitations"


def _start():
    return (datetime.now(TPE) + timedelta(days=3)).replace(hour=19, minute=0, second=0, microsecond=0)


@pytest.fixture
def game(client, make_invitation, world, now_override):
    """發起人 Ann（7）、參加者 Bob（9）與 Cat，已結算鎖定，現在是開打後 1 小時。"""
    start = _start()
    inv = make_invitation(host_id=7, start=start)
    client.post(f"{INV}/{inv['id']}/join", headers=bearer(9))
    cat = world.player("cat", level_id=3)
    client.post(f"{INV}/{inv['id']}/join", headers=bearer(cat))
    world.set_invitation(inv["id"], status="locked", locked_headcount=3, locked_at=datetime.now(timezone.utc))
    now_override((start + timedelta(hours=1)).astimezone(timezone.utc))
    return {"id": inv["id"], "bob": 9, "cat": cat, "start": start}


def _confirm(client, inv_id, marks, user_id=7):
    return client.post(f"{INV}/{inv_id}/attendance", json={"marks": marks}, headers=bearer(user_id))


def _marks(game, bob="attended", cat="no_show"):
    return [{"user_id": game["bob"], "result": bob}, {"user_id": game["cat"], "result": cat}]


def _penalty_rows(world, inv_id):
    world.db.rollback()
    return [tuple(r) for r in world.db.execute(text(
        "SELECT user_id, type, points FROM penalties WHERE invitation_id = :i ORDER BY user_id"), {"i": inv_id})]


# ---- POST /invitations/{id}/attendance ----

def test_confirm_matches_docs_example(client, game, world, member3_calls):
    r = _confirm(client, game["id"], _marks(game))
    assert r.status_code == 200
    # 回應的 points 是正數，表示扣了幾分（決議 12）
    assert r.json() == {"status": "completed", "penalties": [{"user_id": game["cat"], "type": "participant_no_show", "points": 10}]}
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=game["id"]) == "completed"
    # penalties 存負數；信譽扣 10 分
    assert _penalty_rows(world, game["id"]) == [(game["cat"], "participant_no_show", -10)]
    assert world.scalar("SELECT credit_score FROM users WHERE id = :u", u=game["cat"]) == 90
    assert world.scalar("SELECT credit_score FROM users WHERE id = 9") == 100
    # 呼叫成員 3 的方法用約定的簽名
    assert ("apply_penalty", (game["cat"], "participant_no_show", 10, {"invitation_id": game["id"]})) in member3_calls


def test_confirm_writes_attend_status(client, game, world):
    _confirm(client, game["id"], _marks(game))
    rows = dict(world.db.execute(text(
        "SELECT user_id, attend_status FROM participations WHERE invitation_id = :i"), {"i": game["id"]}).all())
    # 發起人不在 marks 裡，維持 registered（docs/03：逐一標記發起人以外的參加者）
    assert rows == {7: "registered", 9: "attended", game["cat"]: "no_show"}


def test_confirm_all_attended(client, game, world):
    r = _confirm(client, game["id"], _marks(game, cat="attended"))
    assert r.json() == {"status": "completed", "penalties": []}
    assert _penalty_rows(world, game["id"]) == []


def test_confirm_all_no_show(client, game, world):
    r = _confirm(client, game["id"], _marks(game, bob="no_show", cat="no_show"))
    assert sorted(p["user_id"] for p in r.json()["penalties"]) == sorted([9, game["cat"]])


def test_confirm_twice_does_not_deduct_twice(client, game, world):
    """重複送出：第二次回 ALREADY_CONFIRMED，不會再扣分（決議 4、NFR-04）。"""
    assert _confirm(client, game["id"], _marks(game)).status_code == 200
    r = _confirm(client, game["id"], _marks(game, bob="no_show"))
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_CONFIRMED"
    assert _penalty_rows(world, game["id"]) == [(game["cat"], "participant_no_show", -10)]
    assert world.scalar("SELECT credit_score FROM users WHERE id = :u", u=game["cat"]) == 90
    assert world.scalar("SELECT attend_status FROM participations WHERE invitation_id = :i AND user_id = 9", i=game["id"]) == "attended"


def test_penalty_unique_is_last_defense(client, game, world):
    """就算邀約單被改回 locked 再送一次，penalties 的唯一約束也讓同一人同一張單只扣一次。"""
    _confirm(client, game["id"], _marks(game))
    world.set_invitation(game["id"], status="locked")
    r = _confirm(client, game["id"], _marks(game))
    assert r.status_code == 200 and r.json()["penalties"] == []  # 這次沒有真的扣
    assert world.scalar("SELECT credit_score FROM users WHERE id = :u", u=game["cat"]) == 90
    assert len(_penalty_rows(world, game["id"])) == 1


def test_concurrent_confirm_only_once(client, game, world):
    """同時送出 5 次：只有 1 次成功，其他回 ALREADY_CONFIRMED，只扣一次分（NFR-04）。"""
    n = 5
    barrier = threading.Barrier(n)
    results = [None] * n

    def worker(i):
        barrier.wait()
        results[i] = _confirm(client, game["id"], _marks(game))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(r.status_code for r in results) == [200] + [409] * (n - 1)
    assert {r.json()["code"] for r in results if r.status_code == 409} == {"ALREADY_CONFIRMED"}
    assert len(_penalty_rows(world, game["id"])) == 1
    assert world.scalar("SELECT credit_score FROM users WHERE id = :u", u=game["cat"]) == 90


def test_confirm_not_host(client, game):
    r = _confirm(client, game["id"], _marks(game), user_id=9)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


def test_confirm_not_host_checked_before_completed(client, game):
    _confirm(client, game["id"], _marks(game))
    assert _confirm(client, game["id"], _marks(game), user_id=9).json()["code"] == "FORBIDDEN"


@pytest.mark.parametrize("status", ["open", "cancelled"])
def test_confirm_not_locked(client, game, world, status):
    world.set_invitation(game["id"], status=status)
    r = _confirm(client, game["id"], _marks(game))
    assert r.status_code == 409 and r.json()["code"] == "ATTENDANCE_NOT_ALLOWED_YET"


def test_confirm_before_start(client, game, now_override):
    """還沒到開打時間不能確認；剛好開打就可以。"""
    now_override((game["start"] - timedelta(seconds=1)).astimezone(timezone.utc))
    assert _confirm(client, game["id"], _marks(game)).json()["code"] == "ATTENDANCE_NOT_ALLOWED_YET"
    now_override(game["start"].astimezone(timezone.utc))
    assert _confirm(client, game["id"], _marks(game)).status_code == 200


def test_confirm_completed_checked_before_time(client, game, world, now_override):
    """已完成的單就算時間不對，也回 ALREADY_CONFIRMED（決議 4）。"""
    world.set_invitation(game["id"], status="completed")
    now_override((game["start"] - timedelta(hours=5)).astimezone(timezone.utc))
    assert _confirm(client, game["id"], _marks(game)).json()["code"] == "ALREADY_CONFIRMED"


@pytest.mark.parametrize(
    "marks_of",
    [
        lambda g: [{"user_id": g["bob"], "result": "attended"}],  # 漏掉 Cat
        lambda g: _marks(g) + [{"user_id": 7, "result": "attended"}],  # 包含發起人
        lambda g: _marks(g) + [{"user_id": 21, "result": "no_show"}],  # 不是參加者
        lambda g: _marks(g) + [{"user_id": g["bob"], "result": "no_show"}],  # 重複
        lambda g: [],
    ],
)
def test_confirm_marks_must_cover_exactly_others(client, game, world, marks_of):
    r = _confirm(client, game["id"], marks_of(game))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert r.json()["details"]["fields"][0]["field"] == "marks"
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=game["id"]) == "locked"
    assert _penalty_rows(world, game["id"]) == []


def test_confirm_marks_error_lists_ids(client, game):
    r = _confirm(client, game["id"], [{"user_id": game["bob"], "result": "attended"}, {"user_id": 21, "result": "attended"}])
    details = r.json()["details"]
    assert details["missing_user_ids"] == [game["cat"]] and details["unexpected_user_ids"] == [21]


@pytest.mark.parametrize("body", [{"marks": [{"user_id": 9, "result": "late"}]}, {}, {"marks": "x"}])
def test_confirm_body_validation(client, game, body):
    r = client.post(f"{INV}/{game['id']}/attendance", json=body, headers=headers())
    assert r.status_code == 422


def test_confirm_only_host_when_nobody_joined(client, make_invitation, world, now_override):
    """只有發起人一個人：marks 是空陣列，直接完成。"""
    start = _start()
    inv = make_invitation(start=start)
    world.set_invitation(inv["id"], status="locked", locked_headcount=1)
    now_override((start + timedelta(hours=1)).astimezone(timezone.utc))
    assert _confirm(client, inv["id"], []).json() == {"status": "completed", "penalties": []}


def test_confirm_not_found(client):
    r = _confirm(client, 999, [])
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_confirm_player_only(client, game, role):
    r = client.post(f"{INV}/{game['id']}/attendance", json={"marks": _marks(game)}, headers=headers(role))
    assert r.status_code == 403


def test_confirm_rolls_back_when_penalty_fails(client, game, world, monkeypatch):
    """扣分失敗時整筆回滾：出席狀態、邀約單狀態都不變（NFR-04）。"""
    from app.errors import AppError
    from app.penalties import service as penalties_service

    def broken(*args, **kwargs):
        raise AppError("NOT_FOUND")

    monkeypatch.setattr(penalties_service, "apply_penalty", broken)
    assert _confirm(client, game["id"], _marks(game)).status_code == 404
    assert world.scalar("SELECT status FROM invitations WHERE id = :i", i=game["id"]) == "locked"
    assert world.scalar("SELECT attend_status FROM participations WHERE invitation_id = :i AND user_id = 9", i=game["id"]) == "registered"


# ---- PATCH /invitations/{id}/participants/{user_id}/pay-status ----

def _pay(client, inv_id, user_id, pay_status, as_user=7):
    return client.patch(f"{INV}/{inv_id}/participants/{user_id}/pay-status", json={"pay_status": pay_status},
                        headers=bearer(as_user))


def test_pay_status(client, game, world):
    r = _pay(client, game["id"], 9, "paid")
    assert r.status_code == 200 and r.json() == {"invitation_id": game["id"], "user_id": 9, "pay_status": "paid"}
    assert world.scalar("SELECT pay_status FROM participations WHERE invitation_id = :i AND user_id = 9", i=game["id"]) == "paid"
    assert _pay(client, game["id"], 9, "unpaid").json()["pay_status"] == "unpaid"


def test_pay_status_host_self(client, game):
    assert _pay(client, game["id"], 7, "paid").status_code == 200


def test_pay_status_not_host(client, game):
    r = _pay(client, game["id"], 9, "paid", as_user=9)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


def test_pay_status_not_participant(client, game):
    r = _pay(client, game["id"], 21, "paid")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_pay_status_invitation_not_found(client):
    r = _pay(client, 999, 9, "paid")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_pay_status_forbidden_checked_before_participant(client, game):
    assert _pay(client, game["id"], 21, "paid", as_user=9).json()["code"] == "FORBIDDEN"


def test_pay_status_validation(client, game):
    assert _pay(client, game["id"], 9, "refunded").status_code == 422


def test_pay_status_after_completed(client, game):
    _confirm(client, game["id"], _marks(game))
    assert _pay(client, game["id"], 9, "paid").status_code == 200


def _pay_response_schema():
    """OpenAPI 裡這支端點 200 回應的 schema（前端的型別由它產生）。"""
    spec = app.openapi()
    path = spec["paths"][f"{API}/invitations/{{invitation_id}}/participants/{{user_id}}/pay-status"]
    schema = path["patch"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert "$ref" in schema, f"OpenAPI 沒有宣告回應型別：{schema}"
    name = schema["$ref"].rsplit("/", 1)[-1]
    return name, spec["components"]["schemas"][name]


def test_pay_status_openapi_declares_response_type():
    name, schema = _pay_response_schema()
    assert name == "ParticipantPayOut"
    assert sorted(schema["required"]) == ["invitation_id", "pay_status", "user_id"]
    props = schema["properties"]
    assert sorted(props) == ["invitation_id", "pay_status", "user_id"]
    assert props["invitation_id"]["type"] == "integer" and props["user_id"]["type"] == "integer"
    assert props["pay_status"]["type"] == "string" and props["pay_status"]["enum"] == ["unpaid", "paid"]


@pytest.mark.parametrize("pay_status", ["paid", "unpaid"])
def test_pay_status_response_matches_openapi_schema(client, game, pay_status):
    _, schema = _pay_response_schema()
    body = _pay(client, game["id"], 9, pay_status).json()
    assert set(body) == set(schema["properties"])  # 不多也不少欄位
    python_types = {"integer": int, "string": str}
    for field, rule in schema["properties"].items():
        assert type(body[field]) is python_types[rule["type"]], field
        if "enum" in rule:
            assert body[field] in rule["enum"], field


# ---- S-10 的流程：從詳情拿 user_id，再確認出席、更新付款（PR #50） ----

def test_s10_flow_uses_user_ids_from_detail(client, game):
    """發起人看詳情拿到參加者的 user_id（排除發起人）組 marks 送出，再更新付款，詳情跟著變。"""
    detail = client.get(f"{INV}/{game['id']}", headers=bearer(7)).json()
    others = [p for p in detail["participants"] if not p["is_host"]]
    assert sorted(p["user_id"] for p in others) == sorted([game["bob"], game["cat"]])
    marks = [{"user_id": p["user_id"], "result": "no_show" if p["user_id"] == game["cat"] else "attended"}
             for p in others]
    assert _confirm(client, game["id"], marks).status_code == 200

    r = client.patch(f"{INV}/{game['id']}/participants/{game['bob']}/pay-status",
                     json={"pay_status": "paid"}, headers=bearer(7))
    assert r.status_code == 200

    parts = {p["user_id"]: p for p in client.get(f"{INV}/{game['id']}", headers=bearer(7)).json()["participants"]}
    assert parts[7]["attend_status"] == "registered"  # 發起人自己不標記（docs/03）
    assert (parts[game["bob"]]["attend_status"], parts[game["bob"]]["pay_status"]) == ("attended", "paid")
    assert (parts[game["cat"]]["attend_status"], parts[game["cat"]]["pay_status"]) == ("no_show", "unpaid")
