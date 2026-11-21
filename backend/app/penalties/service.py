"""信譽扣分與門檻檢查（假實作，回傳 docs/04 的範例資料）。

真實作要點（docs/03 第 4 章）：
- apply_penalty：points 參數傳「正數的扣分值」（設定檔的 PENALTY_*），寫入 penalties 時存成負數；
  以 insert ... on conflict do nothing，只有真的插入時才用單一 UPDATE 扣 users.credit_score
  （GREATEST(0, credit_score - points)），同一事件只扣一次。
- adjust_credit：管理員調整，points = delta（可正可負）並寫入 reason，不受唯一索引限制。
- 回應裡的 penalty_points、points（取消預約、確認出席）仍是正數，表示扣了幾分；
  只有信譽紀錄（GET /me/credit）的 points 是變動值，扣分為負數。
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
    """對應 docs/04 5.8 的範例：扣分為負數，admin_adjust 才有 reason。"""
    return [
        {
            "id": 1,
            "type": "late_cancel",
            "points": -10,
            "reason": None,
            "invitation_id": None,
            "reservation_id": 18,
            "created_at": "2026-11-19T10:00:00+08:00",
        },
        {
            "id": 2,
            "type": "admin_adjust",
            "points": 5,
            "reason": "申訴成功",
            "invitation_id": None,
            "reservation_id": None,
            "created_at": "2026-11-21T09:00:00+08:00",
        },
    ]
