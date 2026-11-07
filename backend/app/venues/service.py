"""球場與時段服務（假實作）。真實作由成員 3 完成：搜尋、距離排序、時段維護。"""
from app.errors import AppError

_VENUE = {
    "id": 3,
    "name": "示範羽球館",
    "address": "桃園市示範路 1 號",
    "latitude": 24.9651,
    "longitude": 121.1910,
}
_COURTS = [
    {"id": 10, "court_no": "A1", "floor_type": "木地板", "status": "active"},
    {"id": 11, "court_no": "A2", "floor_type": "PU", "status": "active"},
]
_SLOT = {
    "id": 45, "court_id": 10, "court_no": "A1", "date": "2026-11-20",
    "start_time": "19:00", "end_time": "21:00", "price": 1200, "status": "open",
}


def search_venues(q=None, lat=None, lng=None) -> dict:
    item = {**_VENUE, "min_price": 300}
    if lat is not None and lng is not None:
        item["distance_km"] = 0.5
    return {"items": [item], "page": 1, "page_size": 20, "total": 1}


def get_venue(venue_id: int) -> dict:
    if venue_id == 999:
        raise AppError("NOT_FOUND")
    return {**_VENUE, "id": venue_id, "open_hours": "09:00-22:00", "phone": "03-1234567", "courts": _COURTS}


def list_slots(venue_id: int, date=None) -> list[dict]:
    return [_SLOT, {**_SLOT, "id": 46, "start_time": "21:00", "end_time": "23:00", "price": 900}]


def get_slot(slot_id: int) -> dict:
    """給 reservations.service 呼叫：取得時段資訊。"""
    if slot_id == 998:
        raise AppError("SLOT_NOT_OPEN")
    if slot_id == 999:
        raise AppError("SLOT_TAKEN")
    return {**_SLOT, "id": slot_id, "venue": {"id": 3, "name": "示範羽球館"}}


def my_venues() -> list[dict]:
    return [{**_VENUE, "open_hours": "09:00-22:00", "phone": "03-1234567", "courts": _COURTS}]


def create_venue(data) -> dict:
    return {**data.model_dump(), "id": 4, "courts": []}


def update_venue(venue_id: int, data) -> dict:
    return {**data.model_dump(), "id": venue_id, "courts": _COURTS}


def create_court(venue_id: int, data) -> dict:
    return {"id": 12, **data.model_dump()}


def update_court(court_id: int, data) -> dict:
    return {"id": court_id, **data.model_dump()}


def create_slot(court_id: int, data) -> dict:
    return {
        "id": 47, "court_id": court_id, "court_no": "A1", "date": data.date,
        "start_time": data.start_time.strftime("%H:%M"), "end_time": data.end_time.strftime("%H:%M"),
        "price": data.price, "status": "open",
    }


def update_slot(slot_id: int, data) -> dict:
    return {**_SLOT, "id": slot_id, **data.model_dump(exclude_none=True)}
