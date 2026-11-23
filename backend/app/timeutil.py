"""時間共用函式。所有時間以 Asia/Taipei 解讀（BR-15、ADR-08）。"""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.config import settings

TZ = ZoneInfo(settings.timezone)


def now_taipei() -> datetime:
    return datetime.now(TZ)


def today_taipei() -> date:
    return now_taipei().date()


def slot_start_at(slot_date: date, start_time: time) -> datetime:
    """時段的開打時間（帶時區）。免費取消期限、結算時間、出席確認時間都由它推算。"""
    return datetime.combine(slot_date, start_time, tzinfo=TZ)
