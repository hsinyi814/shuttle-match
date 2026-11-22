"""仍是假資料的端點：列表與詳情（任務 3b）、退出與取消（任務 4）、出席確認（任務 6）、結算（任務 5）。
發起與報名見 test_create_join.py。"""
import pytest

from app.invitations.service import per_person_fee
from tests.conftest import API, headers


@pytest.mark.parametrize("fee,n,expected", [(1200, 3, 400), (1000, 3, 334), (1200, 1, 1200)])
def test_per_person_fee_rounds_up(fee, n, expected):
    assert per_person_fee(fee, n) == expected


def test_list_and_detail(client):
    assert client.get(f"{API}/invitations", headers=headers()).json()["total"] == 2
    d = client.get(f"{API}/invitations/12", headers=headers()).json()
    assert d["my_status"] == "not_joined" and d["participants"][0]["is_host"] is True
    assert "account" not in d["participants"][0]  # NFR-06：只顯示暱稱與分級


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
