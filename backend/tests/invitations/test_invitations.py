"""仍是假資料的端點：出席確認（任務 6）。
發起與報名見 test_create_join.py；退出與取消見 test_leave_cancel.py；結算見 test_settle.py；列表與詳情見 test_list_detail.py。"""
import pytest

from app.invitations.service import per_person_fee
from tests.conftest import API, headers


@pytest.mark.parametrize("fee,n,expected", [(1200, 3, 400), (1000, 3, 334), (1200, 1, 1200)])
def test_per_person_fee_rounds_up(fee, n, expected):
    assert per_person_fee(fee, n) == expected


def test_attendance(client):
    marks = {"marks": [{"user_id": 9, "result": "attended"}, {"user_id": 11, "result": "no_show"}]}
    r = client.post(f"{API}/invitations/12/attendance", json=marks, headers=headers())
    assert r.json() == {"status": "completed", "penalties": [{"user_id": 11, "type": "participant_no_show", "points": 10}]}
