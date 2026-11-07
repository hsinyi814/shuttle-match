"""信譽扣分與門檻檢查（假實作，回傳 docs/04 的範例資料）。

真實作要點（docs/03 第 4 章）：apply_penalty 以 insert ... on conflict do nothing，
只有真的插入時才扣 users.credit_score，同一事件只扣一次。
"""
from app.config import settings
from app.errors import AppError


def ensure_can_book(user_id: int, credit_score: int = 100) -> None:
    """信譽低於門檻不可預約與報名（BR-11）。"""
    if credit_score < settings.credit_min_to_book:
        raise AppError("CREDIT_TOO_LOW")


def apply_penalty(user_id: int, type_: str, points: int, **ref) -> dict:
    return {"user_id": user_id, "type": type_, "points": points}


def list_penalties(user_id: int) -> list[dict]:
    return [
        {
            "id": 1,
            "type": "late_cancel",
            "points": 10,
            "invitation_id": None,
            "reservation_id": 18,
            "created_at": "2026-11-20T10:00:00+08:00",
        }
    ]
