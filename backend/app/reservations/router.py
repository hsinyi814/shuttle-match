from datetime import date as Date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import CurrentUser, require_roles
from app.reservations import service
from app.reservations.schemas import (
    AttendanceIn, AttendanceOut, CancelOut, PayStatusIn, ReservationCreate, ReservationOut,
)
from app.schemas_common import Page

router = APIRouter(tags=["reservations"])
player = require_roles("player")
owner = require_roles("venue_owner")


@router.post("/reservations", response_model=ReservationOut, status_code=201)
def create_reservation(body: ReservationCreate, user: CurrentUser = Depends(player), db: Session = Depends(get_db)):
    return service.create(db, user, body.slot_id)


@router.get("/me/reservations", response_model=Page[ReservationOut])
def my_reservations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(player),
    db: Session = Depends(get_db),
):
    return service.list_mine(db, user, page, page_size)


@router.get("/reservations/{reservation_id}", response_model=ReservationOut)
def get_reservation(
    reservation_id: int,
    user: CurrentUser = Depends(require_roles("player", "venue_owner")),
    db: Session = Depends(get_db),
):
    return service.get(db, user, reservation_id)


@router.delete("/reservations/{reservation_id}", response_model=CancelOut)
def cancel_reservation(reservation_id: int, user: CurrentUser = Depends(player), db: Session = Depends(get_db)):
    return service.cancel(db, user, reservation_id)


@router.get("/venue-owner/reservations", response_model=Page[ReservationOut])
def owner_reservations(
    venue_id: int | None = None,
    date: Date | None = None,
    status: Literal["active", "cancelled", "completed", "no_show"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(owner),
    db: Session = Depends(get_db),
):
    return service.list_for_owner(db, user, venue_id, date, status, page, page_size)


@router.patch("/reservations/{reservation_id}/pay-status", response_model=ReservationOut)
def set_pay_status(
    reservation_id: int, body: PayStatusIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)
):
    return service.set_pay_status(db, user, reservation_id, body.pay_status)


@router.patch("/reservations/{reservation_id}/attendance", response_model=AttendanceOut)
def confirm_attendance(
    reservation_id: int, body: AttendanceIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)
):
    return service.confirm_attendance(db, user, reservation_id, body.result)
