from tests.conftest import API, headers


def test_create_matches_docs_example(client):
    r = client.post(f"{API}/reservations", json={"slot_id": 45}, headers=headers())
    assert r.status_code == 201
    data = r.json()
    assert data["id"] == 18 and data["total_fee"] == 1200 and data["invitation_id"] is None
    assert data["slot"] == {
        "id": 45, "date": "2026-11-20", "start_time": "19:00", "end_time": "21:00",
        "court_no": "A1", "venue": {"id": 3, "name": "示範羽球館"},
    }


def test_slot_taken_and_not_open(client):
    r = client.post(f"{API}/reservations", json={"slot_id": 999}, headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "SLOT_TAKEN"
    r = client.post(f"{API}/reservations", json={"slot_id": 998}, headers=headers())
    assert r.json()["code"] == "SLOT_NOT_OPEN"


def test_list_mine(client):
    assert client.get(f"{API}/me/reservations", headers=headers()).json()["total"] == 2


def test_cancel_matches_docs_example(client):
    r = client.delete(f"{API}/reservations/18", headers=headers())
    assert r.json() == {"id": 18, "status": "cancelled", "late_cancel": True, "penalty_points": 10}


def test_cancel_with_locked_invitation(client):
    r = client.delete(f"{API}/reservations/997", headers=headers())
    assert r.status_code == 409 and r.json()["code"] == "RESERVATION_HAS_LOCKED_INVITATION"


def test_owner_endpoints(client):
    h = headers("venue_owner")
    assert client.get(f"{API}/venue-owner/reservations", headers=h).status_code == 200
    assert client.patch(f"{API}/reservations/18/pay-status", json={"pay_status": "paid"}, headers=h).json()["pay_status"] == "paid"
    r = client.patch(f"{API}/reservations/18/attendance", json={"result": "no_show"}, headers=h)
    assert r.json() == {"id": 18, "status": "no_show", "penalty": {"type": "host_no_show", "points": 20}}


def test_player_cannot_use_owner_endpoints(client):
    assert client.get(f"{API}/venue-owner/reservations", headers=headers()).status_code == 403
