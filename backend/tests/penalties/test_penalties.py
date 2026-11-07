import pytest

from app.errors import AppError
from app.penalties import service


def test_credit_below_threshold_is_rejected():
    with pytest.raises(AppError) as exc:
        service.ensure_can_book(7, credit_score=59)
    assert exc.value.code == "CREDIT_TOO_LOW"


def test_credit_at_threshold_is_allowed():
    service.ensure_can_book(7, credit_score=60)


def test_apply_penalty_returns_record():
    assert service.apply_penalty(11, "participant_no_show", 10, invitation_id=12) == {
        "user_id": 11, "type": "participant_no_show", "points": 10,
    }
