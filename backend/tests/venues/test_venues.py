"""球場、場地、時段維護與搜尋（UC-03、10、11；docs/04 4.2）。"""
from datetime import time, timedelta

from app.reservations.models import Reservation
from app.timeutil import today_taipei
from app.venues import service
from app.venues.models import TimeSlot
from tests.conftest import API
from tests.factories import make_court, make_reservation, make_slot, make_user, make_venue

VENUE = {
    "name": "中央羽球館", "address": "桃園市中壢區中大路 300 號", "latitude": 24.968,
    "longitude": 121.195, "open_hours": "09:00-22:00", "phone": "03-0000000",
}


def slot_body(days=5, start="19:00", end="21:00", price=600):
    return {"date": (today_taipei() + timedelta(days=days)).isoformat(),
            "start_time": start, "end_time": end, "price": price}


def _status(db, slot_id):
    db.expire_all()
    return db.get(TimeSlot, slot_id).status


# ---------- 權限 ----------


def test_player_cannot_manage(api, db):
    player = make_user(db, "ann")
    r = api.as_user(player).post(f"{API}/venues", json=VENUE)
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


def test_owner_cannot_touch_others_venue(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    other = make_user(db, "other", role="venue_owner")
    venue = make_venue(db, owner)
    court = make_court(db, venue)
    slot = make_slot(db, court)
    c = api.as_user(other)
    assert c.put(f"{API}/venues/{venue.id}", json=VENUE).json()["code"] == "FORBIDDEN"
    assert c.post(f"{API}/venues/{venue.id}/courts", json={"court_no": "B1"}).json()["code"] == "FORBIDDEN"
    assert c.put(f"{API}/courts/{court.id}", json={"court_no": "A1"}).json()["code"] == "FORBIDDEN"
    assert c.post(f"{API}/courts/{court.id}/slots", json=slot_body()).json()["code"] == "FORBIDDEN"
    assert c.put(f"{API}/slots/{slot.id}", json={"price": 1}).json()["code"] == "FORBIDDEN"
    assert c.delete(f"{API}/slots/{slot.id}").json()["code"] == "FORBIDDEN"


# ---------- 維護流程 ----------


def test_owner_builds_venue_court_and_slot(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    c = api.as_user(owner)

    r = c.post(f"{API}/venues", json=VENUE)
    assert r.status_code == 201
    venue = r.json()
    assert venue["latitude"] == 24.968 and venue["courts"] == []

    r = c.post(f"{API}/venues/{venue['id']}/courts", json={"court_no": "A1", "floor_type": "PU"})
    assert r.status_code == 201
    court = r.json()
    assert court["status"] == "active"

    body = slot_body()
    r = c.post(f"{API}/courts/{court['id']}/slots", json=body)
    assert r.status_code == 201
    assert r.json() == {
        "id": r.json()["id"], "court_id": court["id"], "court_no": "A1", "date": body["date"],
        "start_time": "19:00", "end_time": "21:00", "price": 600, "status": "open",
    }

    mine = c.get(f"{API}/me/venues").json()
    assert [v["name"] for v in mine] == ["中央羽球館"]
    assert [x["court_no"] for x in mine[0]["courts"]] == ["A1"]

    r = c.put(f"{API}/venues/{venue['id']}", json={**VENUE, "name": "改名羽球館"})
    assert r.json()["name"] == "改名羽球館" and len(r.json()["courts"]) == 1


def test_duplicates_are_rejected(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    court = make_court(db, venue, "A1")
    make_court(db, venue, "A2")
    c = api.as_user(owner)

    assert c.post(f"{API}/venues/{venue.id}/courts", json={"court_no": "A1"}).json()["code"] == "COURT_NO_EXISTS"
    assert c.put(f"{API}/courts/{court.id}", json={"court_no": "A2"}).json()["code"] == "COURT_NO_EXISTS"
    assert c.post(f"{API}/courts/{court.id}/slots", json=slot_body()).status_code == 201
    r = c.post(f"{API}/courts/{court.id}/slots", json=slot_body(price=900))
    assert r.status_code == 409 and r.json()["code"] == "SLOT_EXISTS"


def test_slot_end_must_be_after_start(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    court = make_court(db, make_venue(db, owner))
    r = api.as_user(owner).post(f"{API}/courts/{court.id}/slots", json=slot_body(start="21:00", end="19:00"))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_update_price_and_open_close(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    slot = make_slot(db, make_court(db, make_venue(db, owner)), price=600)
    c = api.as_user(owner)
    assert c.put(f"{API}/slots/{slot.id}", json={"price": 800}).json()["price"] == 800
    assert c.put(f"{API}/slots/{slot.id}", json={"status": "closed"}).json()["status"] == "closed"
    assert c.put(f"{API}/slots/{slot.id}", json={"status": "open"}).json()["status"] == "open"


def test_booked_slot_cannot_be_modified_or_deleted(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    slot = make_slot(db, make_court(db, make_venue(db, owner)))
    make_reservation(db, make_user(db, "ann"), slot)
    c = api.as_user(owner)
    r = c.put(f"{API}/slots/{slot.id}", json={"price": 1})
    assert r.status_code == 409 and r.json()["code"] == "SLOT_TAKEN"
    assert c.delete(f"{API}/slots/{slot.id}").json()["code"] == "SLOT_TAKEN"


def test_delete_slot_rules(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    court = make_court(db, make_venue(db, owner))
    c = api.as_user(owner)

    fresh_id = make_slot(db, court, start=time(9, 0), end=time(11, 0)).id
    assert c.delete(f"{API}/slots/{fresh_id}").status_code == 204
    db.expire_all()  # 之後不能再讀 fresh 物件的屬性：該列已刪，重新載入會丟 ObjectDeletedError
    assert db.get(TimeSlot, fresh_id) is None

    closed = make_slot(db, court, start=time(11, 0), end=time(13, 0), status="closed")
    assert c.delete(f"{API}/slots/{closed.id}").json()["code"] == "SLOT_NOT_OPEN"

    # 曾被預約、已取消：時段是 open，但有預約紀錄，只能關閉
    used = make_slot(db, court, start=time(13, 0), end=time(15, 0))
    make_reservation(db, make_user(db, "ann"), used, status="cancelled")
    r = c.delete(f"{API}/slots/{used.id}")
    assert r.status_code == 409 and r.json()["code"] == "HAS_RESERVATION_HISTORY"
    db.expire_all()
    assert db.get(TimeSlot, used.id) is not None


def test_close_court_closes_only_open_slots(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    court = make_court(db, make_venue(db, owner))
    open_slot = make_slot(db, court, start=time(9, 0), end=time(11, 0))
    booked = make_slot(db, court, start=time(11, 0), end=time(13, 0))
    reservation = make_reservation(db, make_user(db, "ann"), booked)
    c = api.as_user(owner)

    r = c.put(f"{API}/courts/{court.id}", json={"court_no": "A1", "status": "closed"})
    assert r.json()["status"] == "closed"
    assert _status(db, open_slot.id) == "closed"
    assert _status(db, booked.id) == "booked"  # 已預約的不受影響
    assert db.get(Reservation, reservation.id).status == "active"

    # 場地關閉時不能開放或新增時段
    assert c.put(f"{API}/slots/{open_slot.id}", json={"status": "open"}).json()["code"] == "COURT_CLOSED"
    assert c.post(f"{API}/courts/{court.id}/slots", json=slot_body()).json()["code"] == "COURT_CLOSED"

    # 重新開放場地：時段維持 closed，由球場方自行開放
    c.put(f"{API}/courts/{court.id}", json={"court_no": "A1", "status": "active"})
    assert _status(db, open_slot.id) == "closed"
    assert c.put(f"{API}/slots/{open_slot.id}", json={"status": "open"}).json()["status"] == "open"


# ---------- 搜尋 ----------


def test_search_keyword_and_distance(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    far = make_venue(db, owner, name="遠的羽球館", address="台北市信義區", latitude=25.0330, longitude=121.5654)
    near = make_venue(db, owner, name="近的羽球館", address="桃園市中壢區", latitude=24.9651, longitude=121.1910)
    court = make_court(db, near)
    make_slot(db, court, start=time(9, 0), end=time(11, 0), price=600)
    make_slot(db, court, start=time(11, 0), end=time(13, 0), price=300)
    c = api.as_user(make_user(db, "ann"))

    body = c.get(f"{API}/venues", params={"lat": 24.9676, "lng": 121.1945}).json()
    assert [v["id"] for v in body["items"]] == [near.id, far.id]
    assert body["items"][0]["distance_km"] < 1 < body["items"][1]["distance_km"]
    assert body["items"][0]["min_price"] == 300
    assert body["items"][1]["min_price"] is None  # 沒有開放時段：欄位仍在，值為 null
    assert (body["page"], body["page_size"], body["total"]) == (1, 20, 2)

    body = c.get(f"{API}/venues", params={"q": "信義"}).json()
    assert [v["name"] for v in body["items"]] == ["遠的羽球館"]
    assert "distance_km" not in body["items"][0]
    assert "min_price" in body["items"][0] and body["items"][0]["min_price"] is None

    body = c.get(f"{API}/venues", params={"page": 2, "page_size": 1}).json()
    assert [v["id"] for v in body["items"]] == [near.id] and body["total"] == 2

    assert c.get(f"{API}/venues", params={"lat": 24.9}).status_code == 422


def test_venue_detail_and_slots(api, db):
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    court = make_court(db, venue)
    day = today_taipei() + timedelta(days=3)
    open_slot = make_slot(db, court, day=day, start=time(9, 0), end=time(11, 0))
    make_slot(db, court, day=day, start=time(11, 0), end=time(13, 0), status="closed")
    booked = make_slot(db, court, day=day, start=time(13, 0), end=time(15, 0))
    ann = make_user(db, "ann")
    make_reservation(db, ann, booked)

    c = api.as_user(ann)
    detail = c.get(f"{API}/venues/{venue.id}").json()
    assert detail["name"] == venue.name and [x["court_no"] for x in detail["courts"]] == ["A1"]
    assert c.get(f"{API}/venues/999999").json()["code"] == "NOT_FOUND"

    url = f"{API}/venues/{venue.id}/slots"
    assert [s["id"] for s in c.get(url, params={"date": day.isoformat()}).json()] == [open_slot.id]
    assert [s["id"] for s in c.get(url, params={"date": day.isoformat(), "status": "booked"}).json()] == [booked.id]
    params = {"date": day.isoformat(), "status": "all"}
    assert c.get(url, params=params).json()["code"] == "FORBIDDEN"
    assert len(api.as_user(owner).get(url, params=params).json()) == 3
    bad = c.get(url, params={"date": day.isoformat(), "status": "foo"})
    assert bad.json()["code"] == "VALIDATION_ERROR"


def test_started_slot_is_hidden(db):
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    yesterday = today_taipei() - timedelta(days=1)
    make_slot(db, make_court(db, venue), day=yesterday)
    assert service.list_slots(db, venue.id, yesterday) == []


# ---------- 給其他模組的函式 ----------


def test_helpers_for_other_modules(db):
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    court = make_court(db, venue)
    slot = make_slot(db, court, price=1200)

    info = service.get_slot_infos(db, [slot.id])[slot.id]
    assert info["court_no"] == "A1" and info["venue"] == {"id": venue.id, "name": venue.name}
    assert info["start_time"] == "19:00" and info["owner_id"] == owner.id
    assert info["slot_start"].utcoffset() == timedelta(hours=8)

    locked = service.lock_slot(db, slot.id)
    assert locked["status"] == "open" and locked["price"] == 1200
    service.mark_booked(db, slot.id)
    db.commit()
    assert _status(db, slot.id) == "booked"

    court.status = "closed"
    db.commit()
    service.release_slot(db, slot.id)
    db.commit()
    assert _status(db, slot.id) == "closed"  # 場地已關閉，釋出後是 closed

    assert service.owner_slot_ids(db, owner.id) == [slot.id]
    assert service.owner_slot_ids(db, owner.id, day=today_taipei()) == []
    assert service.get_venue_locations(db, [venue.id]) == {
        venue.id: {"latitude": 24.9651, "longitude": 121.191},
    }


def test_get_venue_locations_edge_cases(db):
    """invitations 依距離排序邀約單時依賴的行為（決議 20）：空清單回 {}、不存在的 id 不放進結果、重複 id 只出現一次。"""
    owner = make_user(db, "owner", role="venue_owner")
    venue = make_venue(db, owner)
    assert service.get_venue_locations(db, []) == {}
    assert service.get_venue_locations(db, [999999]) == {}
    assert list(service.get_venue_locations(db, [venue.id, 999999, venue.id])) == [venue.id]


def test_haversine():
    assert service.haversine_km(24.9651, 121.1910, 24.9651, 121.1910) == 0
    assert 36 < service.haversine_km(24.9676, 121.1945, 25.0330, 121.5654) < 40
