from datetime import date as Date

from fastapi import APIRouter, Depends, Query, Response

from app.deps import get_current_user, require_roles
from app.schemas_common import Page
from app.venues import service
from app.venues.schemas import (
    CourtIn, CourtOut, SlotIn, SlotOut, SlotUpdate, VenueDetail, VenueIn, VenueListItem,
)

router = APIRouter(tags=["venues"], dependencies=[Depends(get_current_user)])
owner_only = Depends(require_roles("venue_owner"))


@router.get("/venues", response_model=Page[VenueListItem], response_model_exclude_none=True)
def search_venues(
    q: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.search_venues(q, lat, lng)


@router.get("/venues/{venue_id}", response_model=VenueDetail)
def get_venue(venue_id: int):
    return service.get_venue(venue_id)


@router.get("/venues/{venue_id}/slots", response_model=list[SlotOut])
def list_slots(venue_id: int, date: Date | None = None):
    return service.list_slots(venue_id, date)


@router.get("/me/venues", response_model=list[VenueDetail], dependencies=[owner_only])
def my_venues():
    return service.my_venues()


@router.post("/venues", response_model=VenueDetail, status_code=201, dependencies=[owner_only])
def create_venue(body: VenueIn):
    return service.create_venue(body)


@router.put("/venues/{venue_id}", response_model=VenueDetail, dependencies=[owner_only])
def update_venue(venue_id: int, body: VenueIn):
    return service.update_venue(venue_id, body)


@router.post("/venues/{venue_id}/courts", response_model=CourtOut, status_code=201, dependencies=[owner_only])
def create_court(venue_id: int, body: CourtIn):
    return service.create_court(venue_id, body)


@router.put("/courts/{court_id}", response_model=CourtOut, dependencies=[owner_only])
def update_court(court_id: int, body: CourtIn):
    return service.update_court(court_id, body)


@router.post("/courts/{court_id}/slots", response_model=SlotOut, status_code=201, dependencies=[owner_only])
def create_slot(court_id: int, body: SlotIn):
    return service.create_slot(court_id, body)


@router.put("/slots/{slot_id}", response_model=SlotOut, dependencies=[owner_only])
def update_slot(slot_id: int, body: SlotUpdate):
    return service.update_slot(slot_id, body)


@router.delete("/slots/{slot_id}", status_code=204, dependencies=[owner_only])
def delete_slot(slot_id: int):
    return Response(status_code=204)
