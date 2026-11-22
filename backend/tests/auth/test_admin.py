"""管理員端點與 apply_credit_change（任務 7；UC-14～17；docs/04 4.1、5.7；決議 12、13、15、16、17）。

分級是否被使用由資料庫外鍵判斷，auth 不讀 invitations 的表（docs/01 3.1）。

penalties.adjust_credit 是成員 3 的方法，main 上還沒有（CLAUDE.local.md 工作流程第 5 條）：
這裡用 monkeypatch 換成照 docs/03 第 4 章寫的假版本，成員 3 的版本合併後拿掉 fake_adjust_credit，改用真的跑。
"""
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.auth import service as auth_service
from app.errors import AppError
from app.penalties import service as penalties_service
from tests.conftest import API, PASSWORD, bearer, headers

ADMIN = headers("admin")


def _fake_adjust_credit(db, user_id, delta, reason):
    """照約定簽名與 docs/03：寫一筆 admin_adjust（points＝delta 原值、存 reason），透過 auth 改分數，不 commit。"""
    db.execute(
        text("INSERT INTO penalties (user_id, type, points, reason) VALUES (:u, 'admin_adjust', :p, :r)"),
        {"u": user_id, "p": delta, "r": reason},
    )
    auth_service.apply_credit_change(db, user_id, delta)


@pytest.fixture(autouse=True)
def fake_adjust_credit(monkeypatch):
    monkeypatch.setattr(penalties_service, "adjust_credit", _fake_adjust_credit, raising=False)


def _scalar(db, sql, **params):
    db.rollback()  # 讀最新提交的資料
    return db.scalar(text(sql), params)


def _make_invitation(db, min_level_id=4, max_level_id=5) -> int:
    """建一張邀約單（含球場、場地、時段、預約），用來測分級被邀約單使用。"""
    start = datetime.now(timezone.utc) + timedelta(days=3)
    vid = db.scalar(text(
        "INSERT INTO venues (owner_id, name, address, latitude, longitude) "
        "VALUES (2, '示範羽球館', '台北市', 25.03, 121.56) RETURNING id"))
    cid = db.scalar(text("INSERT INTO courts (venue_id, court_no) VALUES (:v, 'A1') RETURNING id"), {"v": vid})
    sid = db.scalar(text(
        "INSERT INTO time_slots (court_id, slot_date, start_time, end_time, price, status) "
        "VALUES (:c, :d, '19:00', '21:00', 1200, 'booked') RETURNING id"), {"c": cid, "d": start.date()})
    rid = db.scalar(text(
        "INSERT INTO reservations (user_id, slot_id, total_fee) VALUES (7, :s, 1200) RETURNING id"), {"s": sid})
    iid = db.scalar(text(
        "INSERT INTO invitations (reservation_id, title, max_players, min_level_id, max_level_id, settle_at) "
        "VALUES (:r, '週五零打', 8, :lo, :hi, :at) RETURNING id"),
        {"r": rid, "lo": min_level_id, "hi": max_level_id, "at": start - timedelta(hours=2)})
    db.commit()
    return iid


# ---- 權限：全部只有 admin ----

ENDPOINTS = [
    ("get", "/admin/users", None),
    ("put", "/admin/users/9/status", {"status": "suspended"}),
    ("post", "/admin/users/9/credit-adjust", {"delta": 5, "reason": "x"}),
    ("post", "/admin/levels", {"name": "傳奇", "sort_order": 6}),
    ("put", "/admin/levels/1", {"name": "新手", "sort_order": 1}),
    ("delete", "/admin/levels/1", None),
]


@pytest.mark.parametrize("method, path, body", ENDPOINTS)
@pytest.mark.parametrize("role", ["player", "venue_owner"])
def test_admin_endpoints_forbidden_for_other_roles(client, db, method, path, body, role):
    kwargs = {"json": body} if body is not None else {}
    r = client.request(method.upper(), f"{API}{path}", headers=headers(role), **kwargs)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    # 沒有任何東西被改到
    assert _scalar(db, "SELECT status FROM users WHERE id = 9") == "active"
    assert _scalar(db, "SELECT count(*) FROM penalties") == 0
    assert _scalar(db, "SELECT count(*) FROM levels") == 5


@pytest.mark.parametrize("method, path, body", ENDPOINTS)
def test_admin_endpoints_require_login(client, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    r = client.request(method.upper(), f"{API}{path}", **kwargs)
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"


def test_admin_suspended_loses_access_immediately(client, db):
    db.execute(text("INSERT INTO users (account, password_hash, nickname, role) VALUES ('admin2', 'x', '管理員二', 'admin')"))
    db.commit()
    admin2 = db.scalar(text("SELECT id FROM users WHERE account = 'admin2'"))
    assert client.put(f"{API}/admin/users/{admin2}/status", json={"status": "suspended"}, headers=ADMIN).status_code == 200
    r = client.get(f"{API}/admin/users", headers=bearer(admin2))
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_SUSPENDED"


# ---- GET /admin/users ----

def _ids(r):
    return [u["id"] for u in r.json()["items"]]


def test_list_users_all(client):
    r = client.get(f"{API}/admin/users", headers=ADMIN)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 6 and data["page"] == 1 and data["page_size"] == 20
    assert _ids(r) == [1, 2, 7, 9, 20, 21]
    assert set(data["items"][0]) == {"id", "account", "nickname", "role", "status", "level_id", "credit_score"}


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"role": "venue_owner"}, [2, 20]),
        ({"status": "pending"}, [20]),
        ({"role": "venue_owner", "status": "pending"}, [20]),  # S-15 待審核清單
        ({"status": "suspended"}, [21]),
        ({"q": "ann"}, [7, 21]),        # 帳號部分比對：ann、banned
        ({"q": "BOB"}, [9]),            # 不分大小寫
        ({"q": "球場"}, [2, 20]),        # 暱稱部分比對
        ({"q": "  bob  "}, [9]),        # 去掉前後空白
        ({"q": "%"}, []),               # % 照字面比對，不是萬用字元
        ({"q": "_"}, []),
        ({"role": "player", "q": "zzz"}, []),
    ],
)
def test_list_users_filters(client, params, expected):
    r = client.get(f"{API}/admin/users", params=params, headers=ADMIN)
    assert r.status_code == 200
    assert _ids(r) == expected and r.json()["total"] == len(expected)


def test_list_users_pagination(client):
    r = client.get(f"{API}/admin/users", params={"page": 2, "page_size": 4}, headers=ADMIN)
    data = r.json()
    assert _ids(r) == [20, 21] and data["total"] == 6 and data["page"] == 2 and data["page_size"] == 4
    r = client.get(f"{API}/admin/users", params={"page": 3, "page_size": 4}, headers=ADMIN)
    assert r.json()["items"] == [] and r.json()["total"] == 6


@pytest.mark.parametrize("params", [{"role": "boss"}, {"status": "rejected"}, {"page": 0}, {"page_size": 101}])
def test_list_users_invalid_params(client, params):
    r = client.get(f"{API}/admin/users", params=params, headers=ADMIN)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


# ---- PUT /admin/users/{id}/status ----

def _status(client, user_id, status):
    return client.put(f"{API}/admin/users/{user_id}/status", json={"status": status}, headers=ADMIN)


def test_approve_pending_owner(client):
    """UC-14：pending 改 active 後就能登入（BR-13）。"""
    login = {"account": "pending", "password": PASSWORD}
    assert client.post(f"{API}/auth/login", json=login).json()["code"] == "ACCOUNT_PENDING"
    r = _status(client, 20, "active")
    assert r.status_code == 200
    assert r.json()["id"] == 20 and r.json()["status"] == "active" and r.json()["role"] == "venue_owner"
    assert client.post(f"{API}/auth/login", json=login).status_code == 200


def test_suspend_takes_effect_on_next_request(client):
    """UC-17：停權後，已發出的 token 下一次請求就回 403（決議 15、BR-14）。"""
    assert client.get(f"{API}/me", headers=headers()).status_code == 200
    r = _status(client, 7, "suspended")
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    r = client.get(f"{API}/me", headers=headers())
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_SUSPENDED"
    login = client.post(f"{API}/auth/login", json={"account": "ann", "password": PASSWORD})
    assert login.json()["code"] == "ACCOUNT_SUSPENDED"


def test_unsuspend(client):
    assert _status(client, 21, "active").json()["status"] == "active"
    assert client.get(f"{API}/me", headers=bearer(21)).status_code == 200


def test_set_status_is_idempotent(client):
    assert _status(client, 9, "active").json()["status"] == "active"
    assert _status(client, 9, "suspended").status_code == 200
    assert _status(client, 9, "suspended").json()["status"] == "suspended"


@pytest.mark.parametrize("status", ["pending", "rejected", ""])
def test_set_status_only_active_or_suspended(client, db, status):
    """審核不通過不呼叫這支，帳號維持 pending（決議 17）；不能把人改回 pending。"""
    r = _status(client, 7, status)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert _scalar(db, "SELECT status FROM users WHERE id = 7") == "active"


def test_set_status_unknown_user(client):
    r = _status(client, 999, "active")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_admin_cannot_change_own_status(client, db):
    r = _status(client, 1, "suspended")
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert _scalar(db, "SELECT status FROM users WHERE id = 1") == "active"


# ---- POST /admin/users/{id}/credit-adjust ----

def _adjust(client, user_id, delta, reason="申訴成功"):
    return client.post(f"{API}/admin/users/{user_id}/credit-adjust", json={"delta": delta, "reason": reason}, headers=ADMIN)


def test_credit_adjust_matches_docs_example(client, db):
    """docs/04 5.7：回應是使用者物件；penalties 有一筆 admin_adjust，points 存 delta 原值、reason 存起來（決議 12、13）。"""
    db.execute(text("UPDATE users SET credit_score = 80 WHERE id = 7"))
    db.commit()
    r = _adjust(client, 7, 5)
    assert r.status_code == 200
    assert r.json() == {
        "id": 7, "account": "ann", "nickname": "Ann", "role": "player",
        "status": "active", "level_id": 3, "credit_score": 85,
    }
    row = db.execute(text("SELECT user_id, type, points, reason, invitation_id, reservation_id FROM penalties")).one()
    assert tuple(row) == (7, "admin_adjust", 5, "申訴成功", None, None)


def test_credit_adjust_negative_and_floor_at_zero(client, db):
    assert _adjust(client, 9, -30, "多次爽約").json()["credit_score"] == 70
    assert _adjust(client, 9, -100, "惡意佔場").json()["credit_score"] == 0
    # 紀錄存的是管理員輸入的 delta，不是實際變動量
    assert [tuple(r) for r in db.execute(text("SELECT points, reason FROM penalties ORDER BY id"))] == [
        (-30, "多次爽約"), (-100, "惡意佔場"),
    ]


def test_credit_adjust_not_unique_per_event(client, db):
    """admin_adjust 不受 uq_penalty_once 限制，同一人可以調整多次。"""
    _adjust(client, 7, 5)
    _adjust(client, 7, 5)
    assert _scalar(db, "SELECT count(*) FROM penalties WHERE user_id = 7") == 2
    assert _scalar(db, "SELECT credit_score FROM users WHERE id = 7") == 110


def test_credit_adjust_trims_reason(client, db):
    _adjust(client, 7, 1, "  補分  ")
    assert _scalar(db, "SELECT reason FROM penalties") == "補分"


@pytest.mark.parametrize(
    "body",
    [
        {"delta": 0, "reason": "x"},
        {"delta": 1001, "reason": "x"},
        {"delta": -1001, "reason": "x"},
        {"delta": 5, "reason": ""},
        {"delta": 5, "reason": "   "},
        {"delta": 5, "reason": "r" * 201},
        {"delta": 5},
        {"reason": "x"},
    ],
)
def test_credit_adjust_validation(client, db, body):
    r = client.post(f"{API}/admin/users/7/credit-adjust", json=body, headers=ADMIN)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert _scalar(db, "SELECT count(*) FROM penalties") == 0


def test_credit_adjust_unknown_user(client, db):
    r = _adjust(client, 999, 5)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    assert _scalar(db, "SELECT count(*) FROM penalties") == 0


def test_credit_adjust_rolls_back_when_penalties_fails(client, db, monkeypatch):
    """penalties 寫到一半失敗時，紀錄和分數都不留下（NFR-04）。"""
    def broken(db_, user_id, delta, reason):
        _fake_adjust_credit(db_, user_id, delta, reason)
        raise AppError("NOT_FOUND")

    monkeypatch.setattr(penalties_service, "adjust_credit", broken, raising=False)
    assert _adjust(client, 7, -20).status_code == 404
    assert _scalar(db, "SELECT count(*) FROM penalties") == 0
    assert _scalar(db, "SELECT credit_score FROM users WHERE id = 7") == 100


def test_credit_adjust_calls_agreed_signature(client, monkeypatch):
    """呼叫成員 3 的方法時用約定的簽名：adjust_credit(db, user_id, delta, reason)。"""
    calls = []

    def spy(db_, user_id, delta, reason):
        calls.append((user_id, delta, reason))
        _fake_adjust_credit(db_, user_id, delta, reason)

    monkeypatch.setattr(penalties_service, "adjust_credit", spy, raising=False)
    _adjust(client, 9, -3, "遲到")
    assert calls == [(9, -3, "遲到")]


# ---- apply_credit_change（給成員 3 的 penalties 呼叫） ----

def test_apply_credit_change_returns_new_score_and_does_not_commit(db):
    assert auth_service.apply_credit_change(db, 7, -10) == 90
    assert auth_service.apply_credit_change(db, 7, -200) == 0
    db.rollback()  # 沒 commit，回滾後分數不變
    assert db.scalar(text("SELECT credit_score FROM users WHERE id = 7")) == 100


def test_apply_credit_change_unknown_user(db):
    with pytest.raises(AppError) as e:
        auth_service.apply_credit_change(db, 999, -10)
    assert e.value.code == "NOT_FOUND"


def test_apply_credit_change_concurrent_updates_not_lost(session_factory):
    """10 筆同時扣 5 分，結果是 50；單一 UPDATE 不會「先讀再寫」互相覆蓋（NFR-04）。"""
    n = 10
    barrier = threading.Barrier(n)
    errors = []

    def worker():
        try:
            with session_factory() as s:
                barrier.wait()
                auth_service.apply_credit_change(s, 7, -5)
                s.commit()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    with session_factory() as s:
        assert s.scalar(text("SELECT credit_score FROM users WHERE id = 7")) == 50


# ---- /admin/levels ----

def test_create_level(client):
    r = client.post(f"{API}/admin/levels", json={"name": " 傳奇 ", "description": "國手", "sort_order": 6}, headers=ADMIN)
    assert r.status_code == 201
    assert r.json() == {"id": 6, "name": "傳奇", "description": "國手", "sort_order": 6}
    assert [l["name"] for l in client.get(f"{API}/levels").json()][-1] == "傳奇"


@pytest.mark.parametrize("body", [{"name": "新手", "sort_order": 9}, {"name": "傳奇", "sort_order": 1}])
def test_create_level_duplicate(client, db, body):
    r = client.post(f"{API}/admin/levels", json=body, headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_EXISTS"
    assert _scalar(db, "SELECT count(*) FROM levels") == 5


@pytest.mark.parametrize(
    "body",
    [{"name": "", "sort_order": 6}, {"name": "  ", "sort_order": 6}, {"name": "x" * 21, "sort_order": 6},
     {"name": "傳奇", "sort_order": 0}, {"name": "傳奇", "sort_order": 10000}, {"name": "傳奇"},
     {"name": "傳奇", "sort_order": 6, "description": "d" * 201}],
)
def test_level_validation(client, body):
    assert client.post(f"{API}/admin/levels", json=body, headers=ADMIN).status_code == 422
    assert client.put(f"{API}/admin/levels/1", json=body, headers=ADMIN).status_code == 422


def test_create_level_unique_constraint_is_last_defense(client, db, monkeypatch):
    monkeypatch.setattr(auth_service, "_ensure_level_unique", lambda *a, **k: None)
    r = client.post(f"{API}/admin/levels", json={"name": "新手", "sort_order": 9}, headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_EXISTS"


def test_concurrent_create_same_level_only_one_succeeds(client, db):
    n = 5
    barrier = threading.Barrier(n)
    codes = []
    lock = threading.Lock()

    def worker(i):
        barrier.wait()
        r = client.post(f"{API}/admin/levels", json={"name": "傳奇", "sort_order": 10 + i}, headers=ADMIN)
        with lock:
            codes.append(r.status_code)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201] + [409] * (n - 1)
    assert _scalar(db, "SELECT count(*) FROM levels WHERE name = '傳奇'") == 1


def test_update_level(client):
    r = client.put(f"{API}/admin/levels/2", json={"name": "入門", "description": None, "sort_order": 2}, headers=ADMIN)
    assert r.status_code == 200
    assert r.json() == {"id": 2, "name": "入門", "description": None, "sort_order": 2}
    assert client.get(f"{API}/levels").json()[1]["name"] == "入門"


def test_update_level_keep_own_name_and_order(client):
    """只改說明時，名稱與排序和自己相同不算重複。"""
    r = client.put(f"{API}/admin/levels/3", json={"name": "中階", "description": "新說明", "sort_order": 3}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["description"] == "新說明"


@pytest.mark.parametrize("body", [{"name": "新手", "sort_order": 2}, {"name": "初階", "sort_order": 1}])
def test_update_level_duplicate(client, db, body):
    r = client.put(f"{API}/admin/levels/2", json=body, headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_EXISTS"
    assert _scalar(db, "SELECT name FROM levels WHERE id = 2") == "初階"


def test_update_level_not_found(client):
    r = client.put(f"{API}/admin/levels/99", json={"name": "傳奇", "sort_order": 6}, headers=ADMIN)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def _level_exists(db, level_id):
    return _scalar(db, "SELECT count(*) FROM levels WHERE id = :i", i=level_id) == 1


def test_delete_unused_level(client, db):
    # 種子使用者只用到 2、3 級
    r = client.delete(f"{API}/admin/levels/1", headers=ADMIN)
    assert r.status_code == 204 and r.content == b""
    assert not _level_exists(db, 1)


def test_delete_level_used_by_user(client, db):
    """被使用者的 level_id 參照：外鍵擋下，轉成 LEVEL_IN_USE。"""
    r = client.delete(f"{API}/admin/levels/3", headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_IN_USE"
    assert _level_exists(db, 3)


@pytest.mark.parametrize("level_id", [4, 5])
def test_delete_level_used_by_invitation(client, db, level_id):
    """被邀約單的 min_level_id、max_level_id 參照（沒有使用者用 4、5 級）：外鍵擋下，轉成 LEVEL_IN_USE。"""
    _make_invitation(db, min_level_id=4, max_level_id=5)
    r = client.delete(f"{API}/admin/levels/{level_id}", headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_IN_USE"
    assert _level_exists(db, level_id)


def test_delete_level_after_reference_removed(client, db):
    """使用者改了分級之後，原本的分級就能刪。"""
    db.execute(text("UPDATE users SET level_id = 3 WHERE level_id = 2"))
    db.commit()
    assert client.delete(f"{API}/admin/levels/2", headers=ADMIN).status_code == 204


def test_delete_level_not_found(client):
    r = client.delete(f"{API}/admin/levels/99", headers=ADMIN)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


# ---- 修改使用中分級的 sort_order ----

def _put_level(client, level_id, name, sort_order, description=None):
    body = {"name": name, "sort_order": sort_order, "description": description}
    return client.put(f"{API}/admin/levels/{level_id}", json=body, headers=ADMIN)


def _level_row(db, level_id):
    db.rollback()
    return tuple(db.execute(text("SELECT name, description, sort_order FROM levels WHERE id = :i"), {"i": level_id}).one())


def test_change_sort_order_of_level_used_by_user(client, db):
    r = _put_level(client, 3, "中階", 30)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_IN_USE"
    assert _level_row(db, 3) == ("中階", "具備基本戰術", 3)


@pytest.mark.parametrize("level_id", [4, 5])
def test_change_sort_order_of_level_used_by_invitation(client, db, level_id):
    _make_invitation(db, min_level_id=4, max_level_id=5)
    r = _put_level(client, level_id, "改名", 40 + level_id)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_IN_USE"
    # 整筆不改，名稱也不會先改掉；分級也沒有被試刪的動作刪掉
    assert _level_row(db, level_id)[2] == level_id and _level_row(db, level_id)[0] != "改名"


@pytest.mark.parametrize("level_id", [3, 4])
def test_rename_level_in_use_is_allowed(client, db, level_id):
    """只改名稱或說明，排序不變，使用中也允許。"""
    _make_invitation(db, min_level_id=4, max_level_id=5)
    r = _put_level(client, level_id, "新名稱", level_id, "新說明")
    assert r.status_code == 200
    assert _level_row(db, level_id) == ("新名稱", "新說明", level_id)


def test_change_sort_order_of_unused_level_is_allowed(client, db):
    # 1 級沒有使用者也沒有邀約單
    r = _put_level(client, 1, "新手", 50)
    assert r.status_code == 200 and r.json()["sort_order"] == 50
    assert _level_row(db, 1)[2] == 50
    assert [l["id"] for l in client.get(f"{API}/levels").json()][-1] == 1


def test_duplicate_checked_before_in_use(client):
    """排序同時重複又使用中時，回 LEVEL_EXISTS。"""
    r = _put_level(client, 3, "中階", 4)
    assert r.status_code == 409 and r.json()["code"] == "LEVEL_EXISTS"


def test_level_probe_waits_for_new_reference(session_factory, client, db):
    """管理員鎖住分級判斷時，另一個交易要把使用者改成這個分級，會等管理員提交後才繼續，
    所以「判斷沒人用 → 改排序」之間不會多出新的參照。"""
    from app.auth import service as svc

    admin_tx = session_factory()
    try:
        level = svc._lock_level(admin_tx, 1)
        assert svc._level_referenced(admin_tx, 1) is False

        done = threading.Event()

        def other():
            with session_factory() as s:
                s.execute(text("UPDATE users SET level_id = 1 WHERE id = 9"))
                s.commit()
            done.set()

        t = threading.Thread(target=other)
        t.start()
        assert not done.wait(0.5)  # 被鎖擋住
        level.sort_order = 50
        admin_tx.commit()
        t.join(5)
        assert done.is_set()
    finally:
        admin_tx.close()
    assert _level_row(db, 1)[2] == 50


# ---- 模組邊界 ----

def test_auth_does_not_import_lower_modules():
    """docs/01 3.1：auth 是最底層，不呼叫 venues、reservations、invitations。"""
    import ast
    from pathlib import Path

    import app.auth

    imported = set()
    for path in Path(app.auth.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
                imported.update(f"{node.module}.{a.name}" for a in node.names)
            elif isinstance(node, ast.Import):
                imported.update(a.name for a in node.names)
    for mod in ("venues", "reservations", "invitations"):
        assert not any(name.startswith(f"app.{mod}") for name in imported), mod
