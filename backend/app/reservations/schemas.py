from datetime import date as Date
from typing import Literal

from pydantic import BaseModel


class ReservationCreate(BaseModel):
    slot_id: int


class VenueRef(BaseModel):
    id: int
    name: str


class ReservationSlot(BaseModel):
    id: int
    date: Date
    start_time: str
    end_time: str
    court_no: str
    venue: VenueRef


class ReservationOut(BaseModel):
    id: int
    status: Literal["active", "cancelled", "completed", "no_show"]
    pay_status: Literal["unpaid", "paid"]
    total_fee: int
    invitation_id: int | None
    slot: ReservationSlot


class CancelOut(BaseModel):
    id: int
    status: Literal["cancelled"]
    late_cancel: bool
    penalty_points: int


class PayStatusIn(BaseModel):
    pay_status: Literal["unpaid", "paid"]


class AttendanceIn(BaseModel):
    result: Literal["attended", "no_show"]


class PenaltyInfo(BaseModel):
    type: str
    points: int


class AttendanceOut(BaseModel):
    id: int
    status: Literal["completed", "no_show"]
    penalty: PenaltyInfo | None = None
