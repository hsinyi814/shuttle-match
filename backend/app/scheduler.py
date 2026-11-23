"""結算排程（UC-13、ADR-04）：APScheduler 每分鐘呼叫 invitations.settle_due(db, now)。

- 結算邏輯在成員 4 的 invitations.settle_due：它自己 commit、回傳鎖定幾張，
  重複或同時執行都安全；這裡只負責每分鐘開一個 Session 呼叫它
- 排程在後端程序內執行，後端固定只開一個 worker（uvicorn 不要加 --workers）
- 設定 SCHEDULER_ENABLED=false 可關閉（例如只想手動結算展示時）
"""
import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.timeutil import now_taipei

logger = logging.getLogger(__name__)

JOB_ID = "settle_due_invitations"
_scheduler: BackgroundScheduler | None = None


def tick(session_factory: Callable[[], Session] = SessionLocal) -> int:
    """執行一次結算，回傳鎖定的邀約單數；出錯只記 log，下一分鐘再試。"""
    from app.invitations import service as invitations_service  # 函式內 import，與其他模組一致

    settle_due = getattr(invitations_service, "settle_due", None)
    if settle_due is None:  # 成員 4 的結算 PR 合併前
        return 0
    db = session_factory()
    try:
        locked = settle_due(db, now_taipei())
        if locked:
            logger.info("結算鎖定 %d 張邀約單", locked)
        return locked
    except Exception:
        db.rollback()
        logger.exception("結算排程執行失敗，下一分鐘重試")
        return 0
    finally:
        db.close()


def start() -> None:
    """啟動每分鐘的結算；重複呼叫不會啟動第二份。"""
    global _scheduler
    if _scheduler is not None:
        return
    scheduler = BackgroundScheduler(timezone=settings.timezone)
    scheduler.add_job(tick, "interval", minutes=1, id=JOB_ID, max_instances=1, coalesce=True, replace_existing=True)
    scheduler.start()
    _scheduler = scheduler
    logger.info("結算排程已啟動，每分鐘執行一次")


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
