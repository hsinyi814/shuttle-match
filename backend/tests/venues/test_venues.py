from tests.conftest import API, headers


def test_search_without_gps_has_no_distance(client):
    item = client.get(f"{API}/venues?q=示範", headers=headers()).json()["items"][0]
    assert "distance_km" not in item and item["min_price"] == 300


def test_search_with_gps_has_distance(client):
    r = client.get(f"{API}/venues?lat=24.9676&lng=121.1945", headers=headers())
    assert r.json()["items"][0]["distance_km"] == 0.5


def test_venue_detail_and_not_found(client):
    assert client.get(f"{API}/venues/3", headers=headers()).json()["courts"][0]["court_no"] == "A1"
    assert client.get(f"{API}/venues/999", headers=headers()).json()["code"] == "NOT_FOUND"


def test_slots(client):
    slots = client.get(f"{API}/venues/3/slots?date=2026-11-20", headers=headers()).json()
    assert slots[0]["start_time"] == "19:00" and slots[0]["status"] == "open"


def test_owner_can_manage_but_player_cannot(client):
    slot = {"date": "2026-11-21", "start_time": "19:00", "end_time": "21:00", "price": 1200}
    assert client.post(f"{API}/courts/10/slots", json=slot, headers=headers("venue_owner")).status_code == 201
    assert client.post(f"{API}/courts/10/slots", json=slot, headers=headers("player")).status_code == 403
    assert client.get(f"{API}/me/venues", headers=headers("venue_owner")).status_code == 200
    assert client.delete(f"{API}/slots/45", headers=headers("venue_owner")).status_code == 204
