from datetime import date as Date
from datetime import time as Time
from typing import Literal

from pydantic import BaseModel, Field


class VenueListItem(BaseModel):
    id: int
    name: str
    address: str
    latitude: float
    longitude: float
    distance_km: float | None = None  # 只在帶 lat、lng 時出現
    min_price: int | None


class CourtOut(BaseModel):
    id: int
    court_no: str
    floor_type: str | None
    status: Literal["active", "closed"]


class VenueDetail(BaseModel):
    id: int
    name: str
    address: str
    latitude: float
    longitude: float
    open_hours: str | None
    phone: str | None
    courts: list[CourtOut]


class SlotOut(BaseModel):
    id: int
    court_id: int
    court_no: str
    date: Date
    start_time: str  # HH:MM
    end_time: str
    price: int
    status: Literal["open", "booked", "closed"]


class VenueIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    address: str = Field(min_length=1, max_length=200)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    open_hours: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)


class CourtIn(BaseModel):
    court_no: str = Field(min_length=1, max_length=20)
    floor_type: str | None = Field(default=None, max_length=30)
    status: Literal["active", "closed"] = "active"


class SlotIn(BaseModel):
    date: Date
    start_time: Time
    end_time: Time
    price: int = Field(ge=0)


class SlotUpdate(BaseModel):
    price: int | None = Field(default=None, ge=0)
    status: Literal["open", "closed"] | None = None
