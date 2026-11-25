from datetime import date as Date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import CurrentUser, get_current_user, require_roles
from app.schemas_common import Page
from app.venues import service
from app.venues.schemas import (
    CourtIn, CourtOut, SlotIn, SlotOut, SlotUpdate, VenueDetail, VenueIn, VenueListItem,
)

router = APIRouter(tags=["venues"])
owner = require_roles("venue_owner")


# exclude_unset：distance_km 只在帶 lat、lng 時放進回應；min_price 沒有開放時段時仍輸出 null
@router.get("/venues", response_model=Page[VenueListItem], response_model_exclude_unset=True)
def search_venues(
    q: str | None = Query(None, max_length=50),
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.search_venues(db, q, lat, lng, page, page_size)


@router.get("/venues/{venue_id}", response_model=VenueDetail)
def get_venue(venue_id: int, _: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.get_venue(db, venue_id)


@router.get("/venues/{venue_id}/slots", response_model=list[SlotOut])
def list_slots(
    venue_id: int,
    date: Date | None = None,
    status: Literal["open", "booked", "closed", "all"] = Query(
        "open", description="open（預設）、booked、closed、all；all 限該球場的球場方（S-13）"
    ),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.list_slots(db, venue_id, date, user, status)


@router.get("/me/venues", response_model=list[VenueDetail])
def my_venues(user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.my_venues(db, user)


@router.post("/venues", response_model=VenueDetail, status_code=201)
def create_venue(body: VenueIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.create_venue(db, user, body)


@router.put("/venues/{venue_id}", response_model=VenueDetail)
def update_venue(venue_id: int, body: VenueIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.update_venue(db, user, venue_id, body)


@router.post("/venues/{venue_id}/courts", response_model=CourtOut, status_code=201)
def create_court(venue_id: int, body: CourtIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.create_court(db, user, venue_id, body)


@router.put("/courts/{court_id}", response_model=CourtOut)
def update_court(court_id: int, body: CourtIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.update_court(db, user, court_id, body)


@router.post("/courts/{court_id}/slots", response_model=SlotOut, status_code=201)
def create_slot(court_id: int, body: SlotIn, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.create_slot(db, user, court_id, body)


@router.put("/slots/{slot_id}", response_model=SlotOut)
def update_slot(slot_id: int, body: SlotUpdate, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    return service.update_slot(db, user, slot_id, body)


@router.delete("/slots/{slot_id}", status_code=204)
def delete_slot(slot_id: int, user: CurrentUser = Depends(owner), db: Session = Depends(get_db)):
    service.delete_slot(db, user, slot_id)
    return Response(status_code=204)
