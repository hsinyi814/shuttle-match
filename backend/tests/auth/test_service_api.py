"""auth 給其他模組呼叫的介面：get_credit_score（決議 22）、hash_password（決議 24）。"""
import pytest
from sqlalchemy import update

from app.auth import service
from app.auth.models import User
from app.auth.security import verify_password
from app.errors import AppError
from tests.conftest import ROLE_USER_IDS

PLAYER = ROLE_USER_IDS["player"]


def test_get_credit_score_reads_current_value(db):
    assert service.get_credit_score(db, PLAYER) == 100
    db.execute(update(User).where(User.id == PLAYER).values(credit_score=55))
    db.commit()
    assert service.get_credit_score(db, PLAYER) == 55


def test_get_credit_score_zero_is_not_treated_as_missing(db):
    db.execute(update(User).where(User.id == PLAYER).values(credit_score=0))
    db.commit()
    assert service.get_credit_score(db, PLAYER) == 0


def test_get_credit_score_unknown_user(db):
    with pytest.raises(AppError) as exc:
        service.get_credit_score(db, 999999)
    assert exc.value.code == "NOT_FOUND"


def test_hash_password_can_be_verified():
    hashed = service.hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)
