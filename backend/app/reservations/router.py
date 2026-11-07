from datetime import date as Date

from fastapi import APIRouter, Depends, Query

from app.deps import CurrentUser, get_current_user, require_roles
from app.reservations import service
from app.reservations.schemas import (
    AttendanceIn, AttendanceOut, CancelOut, PayStatusIn, ReservationCreate, ReservationOut,
)
from app.schemas_common import Page

router = APIRouter(tags=["reservations"])
owner_only = Depends(require_roles("venue_owner"))


@router.post("/reservations", response_model=ReservationOut, status_code=201)
def create_reservation(body: ReservationCreate, user: CurrentUser = Depends(require_roles("player"))):
    return service.create(user, body.slot_id)


@router.get("/me/reservations", response_model=Page[ReservationOut])
def my_reservations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_roles("player")),
):
    return service.list_mine(user)


@router.get("/reservations/{reservation_id}", response_model=ReservationOut)
def get_reservation(
    reservation_id: int, user: CurrentUser = Depends(require_roles("player", "venue_owner"))
):
    return service.get(user, reservation_id)


@router.delete("/reservations/{reservation_id}", response_model=CancelOut)
def cancel_reservation(reservation_id: int, user: CurrentUser = Depends(require_roles("player"))):
    return service.cancel(user, reservation_id)


@router.get("/venue-owner/reservations", response_model=Page[ReservationOut], dependencies=[owner_only])
def owner_reservations(
    venue_id: int | None = None,
    date: Date | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.list_for_owner(venue_id, date, status)


@router.patch("/reservations/{reservation_id}/pay-status", response_model=ReservationOut, dependencies=[owner_only])
def set_pay_status(reservation_id: int, body: PayStatusIn):
    return service.set_pay_status(reservation_id, body.pay_status)


@router.patch("/reservations/{reservation_id}/attendance", response_model=AttendanceOut, dependencies=[owner_only])
def confirm_attendance(reservation_id: int, body: AttendanceIn):
    return service.confirm_attendance(reservation_id, body.result)
