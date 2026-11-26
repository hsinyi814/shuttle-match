"""邀約列表、詳情、我的邀約（任務 3b；UC-07；docs/04 4.4、5.4、5.5；決議 2、5；NFR-06；ADR-09）。"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.conftest import API, bearer, headers
from tests.invitations.conftest import TPE

INV = f"{API}/invitations"
SUMMARY_KEYS = {
    "id", "title", "status", "venue", "court_no", "slot", "max_players", "current_count",
    "min_level", "max_level", "settle_at", "total_fee", "per_person_fee", "host",
}


def _join(client, inv_id, user_id=9):
    return client.post(f"{INV}/{inv_id}/join", headers=bearer(user_id))


def _list(client, user_id=9, **params):
    return client.get(INV, params=params, headers=bearer(user_id))


def _ids(r):
    return [x["id"] for x in r.json()["items"]]


def _day(days, hour=19):
    return (datetime.now(TPE) + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)


# ---- GET /invitations ----

def test_list_summary_format(client, make_invitation):
    inv = make_invitation()
    r = _list(client)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1 and data["page"] == 1 and data["page_size"] == 20
    assert set(data["items"][0]) == SUMMARY_KEYS
    assert data["items"][0] == inv  # 和發起時回的摘要一樣


def test_list_only_open_and_before_settle_at(client, make_invitation, world):
    """預設只回開放中且未過結算時間的（決議 2）。"""
    open_ = make_invitation()
    locked = make_invitation()
    cancelled = make_invitation()
    completed = make_invitation()
    past = make_invitation()
    world.set_invitation(locked["id"], status="locked", locked_headcount=1)
    world.set_invitation(cancelled["id"], status="cancelled")
    world.set_invitation(completed["id"], status="completed", locked_headcount=1)
    world.set_invitation(past["id"], settle_at=datetime.now(timezone.utc) - timedelta(seconds=1))  # 排程還沒跑
    assert _ids(_list(client)) == [open_["id"]]


def test_list_settle_at_boundary(client, make_invitation, now_override):
    inv = make_invitation()
    settle_at = datetime.fromisoformat(inv["settle_at"]).astimezone(timezone.utc)
    now_override(settle_at - timedelta(seconds=1))
    assert _ids(_list(client)) == [inv["id"]]
    now_override(settle_at)
    assert _ids(_list(client)) == []


def test_list_default_order_by_start_time(client, make_invitation):
    late = make_invitation(start=_day(5))
    early = make_invitation(start=_day(3))
    middle = make_invitation(start=_day(4))
    assert _ids(_list(client)) == [early["id"], middle["id"], late["id"]]


def test_list_filter_date(client, make_invitation):
    a = make_invitation(start=_day(3, 9))
    b = make_invitation(start=_day(3, 19))
    make_invitation(start=_day(4))
    r = _list(client, date=_day(3).date().isoformat())
    assert _ids(r) == [a["id"], b["id"]] and r.json()["total"] == 2


@pytest.mark.parametrize("level_id, expected", [(1, []), (2, ["mid"]), (3, ["mid", "high"]), (4, ["mid", "high"]), (5, ["high"])])
def test_list_filter_level(client, make_invitation, level_id, expected):
    made = {
        "mid": make_invitation(start=_day(3), min_level_id=2, max_level_id=4),
        "high": make_invitation(start=_day(4), min_level_id=3, max_level_id=5),
    }
    assert _ids(_list(client, level_id=level_id)) == [made[k]["id"] for k in expected]


def test_list_filter_level_uses_sort_order(client, make_invitation, world):
    """管理員新增排序在 2、3 之間的分級（id 6）：它落在 2～4 的範圍內，用 id 比的話會被排除（決議 5）。"""
    world.db.execute(text("UPDATE levels SET sort_order = sort_order * 10"))
    world.db.execute(text("INSERT INTO levels (id, name, sort_order) VALUES (6, '初中階', 25)"))
    world.db.commit()
    inv = make_invitation(min_level_id=2, max_level_id=4)
    other = make_invitation(min_level_id=4, max_level_id=5)
    assert _ids(_list(client, level_id=6)) == [inv["id"]]
    assert other["id"] not in _ids(_list(client, level_id=6))


def test_list_filter_level_not_found(client):
    r = _list(client, level_id=99)
    assert r.status_code == 422 and r.json()["details"]["fields"][0]["field"] == "level_id"


def test_list_sort_by_distance(client, make_invitation, world, member3_calls):
    """帶 lat、lng 時依球場距離由近到遠：桃園（預設球館）、台北、高雄。"""
    taipei = world.venue("台北館", 25.0330, 121.5654)
    kaohsiung = world.venue("高雄館", 22.6273, 120.3014)
    t = make_invitation(start=_day(5), court_id=taipei)
    k = make_invitation(start=_day(3), court_id=kaohsiung)
    y = make_invitation(start=_day(4))  # 桃園 24.9651, 121.1910
    # 在台北車站附近查詢
    assert _ids(_list(client, lat=25.0478, lng=121.5170)) == [t["id"], y["id"], k["id"]]
    # 在高雄查詢，順序反過來
    assert _ids(_list(client, lat=22.6, lng=120.3)) == [k["id"], y["id"], t["id"]]
    # 沒帶座標時依開打時間
    assert _ids(_list(client)) == [k["id"], y["id"], t["id"]]
    # 用約定的簽名：一次傳所有球館 id
    coords_calls = [args for name, args in member3_calls if name == "get_venue_locations"]
    assert coords_calls and isinstance(coords_calls[0][0], list)


def test_list_distance_with_filters_and_paging(client, make_invitation, world):
    taipei = world.venue("台北館", 25.0330, 121.5654)
    day = _day(3).date().isoformat()
    near = [make_invitation(start=_day(3, 8 + i), court_id=taipei) for i in range(3)]
    far = make_invitation(start=_day(3, 12))
    make_invitation(start=_day(4), court_id=taipei)  # 別天
    r = _list(client, lat=25.04, lng=121.52, date=day, page=1, page_size=2)
    assert r.json()["total"] == 4 and _ids(r) == [near[0]["id"], near[1]["id"]]
    r = _list(client, lat=25.04, lng=121.52, date=day, page=2, page_size=2)
    assert _ids(r) == [near[2]["id"], far["id"]]


@pytest.mark.parametrize(
    "params",
    [{"lat": 25.0}, {"lng": 121.0}, {"lat": 91, "lng": 121}, {"lat": 25, "lng": 181}, {"page": 0}, {"page_size": 101},
     {"date": "2026-13-01"}],
)
def test_list_invalid_params(client, params):
    r = _list(client, **params)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_list_paging(client, make_invitation):
    made = [make_invitation(start=_day(3 + i)) for i in range(5)]
    r = _list(client, page=2, page_size=2)
    assert r.json()["total"] == 5 and r.json()["page"] == 2 and _ids(r) == [made[2]["id"], made[3]["id"]]
    assert _list(client, page=4, page_size=2).json()["items"] == []


def test_list_shows_current_count_and_fee(client, make_invitation):
    inv = make_invitation(fee=1000)
    _join(client, inv["id"], 9)
    item = _list(client).json()["items"][0]
    assert item["current_count"] == 2 and item["per_person_fee"] == 500


def test_list_empty(client):
    assert _list(client).json() == {"items": [], "page": 1, "page_size": 20, "total": 0}


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_list_player_only(client, role):
    assert client.get(INV, headers=headers(role)).status_code == 403


# ---- GET /invitations/{id} ----

def test_detail_matches_docs_example(client, make_invitation, world):
    inv = make_invitation(fee=1200)
    _join(client, inv["id"], 9)
    cat = world.player("cat", level_id=3)
    world.db.execute(text("UPDATE users SET nickname = 'Cat' WHERE id = :i"), {"i": cat})
    world.db.commit()
    _join(client, inv["id"], cat)
    dan = world.player("dan", level_id=None)
    r = client.get(f"{INV}/{inv['id']}", headers=bearer(dan))
    assert r.status_code == 200
    data = r.json()
    assert set(data) == SUMMARY_KEYS | {"participants", "my_status"}
    assert data["current_count"] == 3 and data["per_person_fee"] == 400
    assert data["participants"] == [
        {"nickname": "Ann", "level": "中階", "is_host": True},
        {"nickname": "Bob", "level": "初階", "is_host": False},
        {"nickname": "Cat", "level": "中階", "is_host": False},
    ]
    assert data["my_status"] == "not_joined"


def test_detail_participants_only_nickname_and_level(client, make_invitation):
    """NFR-06：其他參加者只看得到暱稱與分級，不回帳號、user_id 或聯絡方式。"""
    inv = make_invitation()
    _join(client, inv["id"], 9)
    data = client.get(f"{INV}/{inv['id']}", headers=bearer(9)).json()
    for p in data["participants"]:
        assert set(p) == {"nickname", "level", "is_host"}
    raw = client.get(f"{INV}/{inv['id']}", headers=bearer(9)).text
    assert '"account"' not in raw and '"bob"' not in raw and '"user_id"' not in raw


def test_detail_unrated_level_is_null(client, make_invitation, world):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    world.set_user(9, level_id=None)  # 報名後改成未自評（例如管理員重設）
    parts = client.get(f"{INV}/{inv['id']}", headers=bearer(9)).json()["participants"]
    assert parts[1] == {"nickname": "Bob", "level": None, "is_host": False}


def test_detail_host_first(client, make_invitation, world):
    """發起人排第一，其餘依報名先後。"""
    inv = make_invitation(host_id=7)
    a = world.player("aaa", level_id=3)
    b = world.player("bbb", level_id=3)
    _join(client, inv["id"], b)
    _join(client, inv["id"], a)
    names = [p["nickname"] for p in client.get(f"{INV}/{inv['id']}", headers=headers()).json()["participants"]]
    assert names == ["Ann", "bbb", "aaa"]


def test_detail_my_status(client, make_invitation):
    inv = make_invitation(host_id=7)
    assert client.get(f"{INV}/{inv['id']}", headers=bearer(7)).json()["my_status"] == "host"
    assert client.get(f"{INV}/{inv['id']}", headers=bearer(9)).json()["my_status"] == "not_joined"
    _join(client, inv["id"], 9)
    assert client.get(f"{INV}/{inv['id']}", headers=bearer(9)).json()["my_status"] == "joined"


@pytest.mark.parametrize("cols", [{"status": "cancelled"}, {"status": "completed", "locked_headcount": 2}])
def test_detail_any_status(client, make_invitation, world, cols):
    inv = make_invitation()
    _join(client, inv["id"], 9)
    world.set_invitation(inv["id"], **cols)
    r = client.get(f"{INV}/{inv['id']}", headers=headers())
    assert r.status_code == 200 and r.json()["status"] == cols["status"]


def test_detail_locked_fee_uses_locked_headcount(client, make_invitation, world):
    inv = make_invitation(fee=1200)
    _join(client, inv["id"], 9)
    world.set_invitation(inv["id"], status="locked", locked_headcount=3)
    data = client.get(f"{INV}/{inv['id']}", headers=headers()).json()
    assert data["per_person_fee"] == 400 and data["current_count"] == 2


def test_detail_not_found(client):
    r = client.get(f"{INV}/999", headers=headers())
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_detail_player_only(client, make_invitation, role):
    inv = make_invitation()
    assert client.get(f"{INV}/{inv['id']}", headers=headers(role)).status_code == 403


# ---- GET /me/invitations ----

def test_my_invitations_hosted_and_joined(client, make_invitation, world):
    hosted = make_invitation(host_id=9, start=_day(3))
    joined = make_invitation(host_id=7, start=_day(4))
    _join(client, joined["id"], 9)
    make_invitation(host_id=7, start=_day(5))  # 和 Bob 無關
    r = client.get(f"{API}/me/invitations", headers=bearer(9))
    assert r.status_code == 200
    # 依開打時間由新到舊
    assert _ids(r) == [joined["id"], hosted["id"]] and r.json()["total"] == 2
    assert set(r.json()["items"][0]) == SUMMARY_KEYS


def test_my_invitations_any_status(client, make_invitation, world):
    a = make_invitation(host_id=7, start=_day(3))
    b = make_invitation(host_id=7, start=_day(4))
    world.set_invitation(a["id"], status="cancelled")
    world.set_invitation(b["id"], status="completed", locked_headcount=1)
    assert sorted(_ids(client.get(f"{API}/me/invitations", headers=headers()))) == sorted([a["id"], b["id"]])


def test_my_invitations_after_leave(client, make_invitation):
    inv = make_invitation(host_id=7)
    _join(client, inv["id"], 9)
    assert _ids(client.get(f"{API}/me/invitations", headers=bearer(9))) == [inv["id"]]
    client.delete(f"{INV}/{inv['id']}/join", headers=bearer(9))
    assert _ids(client.get(f"{API}/me/invitations", headers=bearer(9))) == []


def test_my_invitations_paging(client, make_invitation):
    made = [make_invitation(host_id=7, start=_day(3 + i)) for i in range(3)]
    r = client.get(f"{API}/me/invitations", params={"page": 2, "page_size": 2}, headers=headers())
    assert r.json()["total"] == 3 and _ids(r) == [made[0]["id"]]


def test_my_invitations_empty(client):
    assert client.get(f"{API}/me/invitations", headers=bearer(9)).json()["total"] == 0


@pytest.mark.parametrize("role", ["venue_owner", "admin"])
def test_my_invitations_player_only(client, role):
    assert client.get(f"{API}/me/invitations", headers=headers(role)).status_code == 403


# ---- 批次取預約摘要（原決議 21 逐筆；期末壓測超過 500 ms 改批次版，見任務 8 報告） ----

def _reservation_id(db, inv_id):
    return db.scalar(text("SELECT reservation_id FROM invitations WHERE id = :id"), {"id": inv_id})


def test_list_and_mine_call_batch_summary_once(client, db, make_invitation, member3_calls):
    invs = [make_invitation(start=_day(2 + i)) for i in range(3)]
    rids = sorted(_reservation_id(db, x["id"]) for x in invs)
    for path in (INV, f"{API}/me/invitations"):
        member3_calls.clear()
        assert sorted(_ids(client.get(path, headers=headers()))) == sorted(x["id"] for x in invs)
        batch_calls = [args for name, args in member3_calls if name == "get_reservation_summaries"]
        # 所有候選單一次取完（_summary 組回應時不再取），不再逐筆呼叫
        assert len(batch_calls) == 1 and sorted(batch_calls[0][0]) == rids, path
        assert not [name for name, _ in member3_calls if name == "get_reservation_summary"], path


def test_list_and_mine_skip_missing_reservation(client, db, make_invitation, monkeypatch):
    from app.reservations import service as reservations_service

    keep = make_invitation(start=_day(2))
    gone = make_invitation(start=_day(3))
    gone_rid = _reservation_id(db, gone["id"])
    real = reservations_service.get_reservation_summaries

    def summaries(db_, rids):  # 批次版查不到的 id 不放進結果
        return {rid: res for rid, res in real(db_, rids).items() if rid != gone_rid}

    monkeypatch.setattr(reservations_service, "get_reservation_summaries", summaries)
    assert _ids(_list(client)) == [keep["id"]]
    assert _ids(client.get(f"{API}/me/invitations", headers=headers())) == [keep["id"]]


def test_list_does_not_swallow_errors(client, make_invitation, monkeypatch):
    from app.errors import AppError
    from app.reservations import service as reservations_service

    make_invitation()

    def broken(db_, rids):
        raise AppError("FORBIDDEN")

    monkeypatch.setattr(reservations_service, "get_reservation_summaries", broken)
    assert _list(client).json()["code"] == "FORBIDDEN"


def test_list_and_mine_same_as_one_by_one(client, make_invitation, world, monkeypatch):
    """改成批次版後回應完全不變：和逐筆呼叫 get_reservation_summary 的回應逐字相同（排序、分頁、篩選、距離、人數與費用）。"""
    from app.errors import AppError
    from app.reservations import service as reservations_service

    taipei = world.venue("台北館", 25.0330, 121.5654)
    kaohsiung = world.venue("高雄館", 22.6273, 120.3014)
    cat = world.player("cat", level_id=4)
    made = [
        make_invitation(start=_day(3, 9), fee=1000),
        make_invitation(start=_day(3, 19), court_id=taipei, min_level_id=1, max_level_id=2),
        make_invitation(start=_day(4), court_id=kaohsiung, max_players=4, fee=900),
        make_invitation(host_id=9, start=_day(5), court_id=taipei, min_level_id=2, max_level_id=5),
        make_invitation(start=_day(6, 10), fee=1500),
    ]
    _join(client, made[0]["id"], 9)
    _join(client, made[0]["id"], cat)
    _join(client, made[2]["id"], cat)
    _join(client, made[3]["id"], 7)

    day3 = _day(3).date().isoformat()
    queries = [
        {}, {"page_size": 2}, {"page": 2, "page_size": 2}, {"page": 9},
        {"date": day3}, {"level_id": 2}, {"level_id": 4}, {"date": day3, "level_id": 2},
        {"lat": 25.0478, "lng": 121.5170}, {"lat": 22.6, "lng": 120.3, "page": 2, "page_size": 2},
        {"lat": 24.96, "lng": 121.19, "date": day3, "level_id": 2},
    ]

    def responses():
        listed = [_list(client, **q).json() for q in queries]
        mine = [client.get(f"{API}/me/invitations", params=q, headers=bearer(uid)).json()
                for uid in (7, 9, cat) for q in ({}, {"page": 2, "page_size": 2})]
        return listed, mine

    batch = responses()
    assert batch[0][0]["total"] == 5  # 確認資料真的有建起來

    single = reservations_service.get_reservation_summary

    def one_by_one(db_, rids):
        infos = {}
        for rid in rids:
            try:
                infos[rid] = single(db_, rid)
            except AppError as exc:
                if exc.code != "NOT_FOUND":
                    raise
        return infos

    monkeypatch.setattr(reservations_service, "get_reservation_summaries", one_by_one)
    assert responses() == batch


# ---- 發起人看得到參加者的 user_id、出席與付款狀態（PR #50；docs/04 5.5；S-10） ----

def test_detail_host_sees_user_id_attend_and_pay(client, make_invitation):
    inv = make_invitation(host_id=7, fee=1200)
    _join(client, inv["id"], 9)
    data = client.get(f"{INV}/{inv['id']}", headers=bearer(7)).json()
    assert data["my_status"] == "host"
    assert data["participants"] == [
        {"user_id": 7, "nickname": "Ann", "level": "中階", "is_host": True,
         "attend_status": "registered", "pay_status": "unpaid"},
        {"user_id": 9, "nickname": "Bob", "level": "初階", "is_host": False,
         "attend_status": "registered", "pay_status": "unpaid"},
    ]
    # exclude_unset 只影響參加者的三個欄位，摘要裡值是 null 的欄位照樣回傳
    assert set(data) == SUMMARY_KEYS | {"participants", "my_status"}


def test_detail_host_view_reflects_attend_and_pay(client, make_invitation, world):
    inv = make_invitation(host_id=7)
    _join(client, inv["id"], 9)
    world.db.execute(text(
        "UPDATE participations SET attend_status = 'no_show', pay_status = 'paid' "
        "WHERE invitation_id = :i AND user_id = 9"), {"i": inv["id"]})
    world.db.commit()
    parts = client.get(f"{INV}/{inv['id']}", headers=bearer(7)).json()["participants"]
    bob = next(p for p in parts if p["user_id"] == 9)
    assert bob["attend_status"] == "no_show" and bob["pay_status"] == "paid"


@pytest.mark.parametrize("viewer", ["joined", "not_joined"])
def test_detail_non_host_does_not_see_host_fields(client, make_invitation, world, viewer):
    """NFR-06：只有發起人看得到 user_id、出席與付款狀態。"""
    inv = make_invitation(host_id=7)
    _join(client, inv["id"], 9)
    uid = 9 if viewer == "joined" else world.player("dan", level_id=3)
    r = client.get(f"{INV}/{inv['id']}", headers=bearer(uid))
    for p in r.json()["participants"]:
        assert set(p) == {"nickname", "level", "is_host"}
    assert '"user_id"' not in r.text and '"attend_status"' not in r.text and '"pay_status"' not in r.text
