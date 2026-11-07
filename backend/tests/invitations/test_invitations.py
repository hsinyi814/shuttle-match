import pytest

from app.invitations.service import per_person_fee
from tests.conftest import API, headers


@pytest.mark.parametrize("fee,n,expected", [(1200, 3, 400), (1000, 3, 334), (1200, 1, 1200)])
def test_per_person_fee_rounds_up(fee, n, expected):
    assert per_person_fee(fee, n) == expected


def test_create_matches_docs_example(client):
    body = {"reservation_id": 18, "title": "週五晚間零打", "max_players": 8, "min_level_id": 2, "max_level_id": 4}
    r = client.post(f"{API}/invitations", json=body, headers=headers())
    assert r.status_code == 201
    data = r.json()
    assert data["current_count"] == 1 and data["per_person_fee"] == 1200
    assert data["settle_at"].startswith("2026-11-20T17:00:00")


def test_create_rejects_bad_max_players(client):
    body = {"reservation_id": 18, "title": "x", "max_players": 21, "min_level_id": 2, "max_level_id": 4}
    assert client.post(f"{API}/invitations", json=body, headers=headers()).status_code == 422


def test_create_already_exists(client):
    body = {"reservation_id": 999, "title": "x", "max_players": 8, "min_level_id": 2, "max_level_id": 4}
    assert client.post(f"{API}/invitations", json=body, headers=headers()).json()["code"] == "INVITATION_EXISTS"


def test_list_and_detail(client):
    assert client.get(f"{API}/invitations", headers=headers()).json()["total"] == 2
    d = client.get(f"{API}/invitations/12", headers=headers()).json()
    assert d["my_status"] == "not_joined" and d["participants"][0]["is_host"] is True
    assert "account" not in d["participants"][0]  # NFR-06：只顯示暱稱與分級


def test_join_matches_docs_example(client):
    r = client.post(f"{API}/invitations/12/join", headers=headers())
    assert r.json() == {"id": 12, "current_count": 4, "per_person_fee": 300, "my_status": "joined"}


@pytest.mark.parametrize("inv_id,code", [
    (999, "INVITATION_FULL"), (998, "INVITATION_CLOSED"),
    (997, "LEVEL_NOT_ALLOWED"), (996, "ALREADY_JOINED"),
])
def test_join_errors(client, inv_id, code):
    assert client.post(f"{API}/invitations/{inv_id}/join", headers=headers()).json()["code"] == code


def test_leave(client):
    assert client.delete(f"{API}/invitations/12/join", headers=headers()).status_code == 204
    assert client.delete(f"{API}/invitations/998/join", headers=headers()).json()["code"] == "INVITATION_LOCKED"
    assert client.delete(f"{API}/invitations/997/join", headers=headers()).json()["code"] == "HOST_CANNOT_LEAVE"


def test_cancel_and_attendance(client):
    assert client.post(f"{API}/invitations/12/cancel", headers=headers()).json()["status"] == "cancelled"
    marks = {"marks": [{"user_id": 9, "result": "attended"}, {"user_id": 11, "result": "no_show"}]}
    r = client.post(f"{API}/invitations/12/attendance", json=marks, headers=headers())
    assert r.json() == {"status": "completed", "penalties": [{"user_id": 11, "type": "participant_no_show", "points": 10}]}


def test_settle_admin_only(client):
    assert client.post(f"{API}/admin/invitations/12/settle", headers=headers()).status_code == 403
    r = client.post(f"{API}/admin/invitations/12/settle", headers=headers("admin"))
    assert r.json()["status"] == "locked" and r.json()["per_person_fee"] == 400
