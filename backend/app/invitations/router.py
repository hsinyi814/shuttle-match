from datetime import date as Date
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import CurrentUser, require_roles
from app.invitations import service
from app.invitations.schemas import (
    AttendanceIn, AttendanceOut, InvitationCreate, InvitationDetail, InvitationSummary,
    JoinOut, ParticipantPayIn, ParticipantPayOut, SettleOut,
)
from app.schemas_common import Page

router = APIRouter(tags=["invitations"])
player = Depends(require_roles("player"))


def get_now() -> datetime:
    """目前時間（UTC）。業務規則的時間判斷都用這個傳進 service，測試可以換掉。"""
    return datetime.now(timezone.utc)


@router.post("/invitations", response_model=InvitationSummary, status_code=201)
def create_invitation(
    body: InvitationCreate,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.create(db, user, body, now)


@router.get("/invitations", response_model=Page[InvitationSummary], dependencies=[player])
def list_invitations(
    date: Date | None = None,
    level_id: int | None = None,
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.list_invitations(db, now, date, level_id, lat, lng, page, page_size)


@router.get("/me/invitations", response_model=Page[InvitationSummary])
def my_invitations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = player,
    db: Session = Depends(get_db),
):
    return service.my_invitations(db, user, page, page_size)


# exclude_unset：只有發起人的回應會放 user_id、attend_status、pay_status，其他人的回應不出現這三個欄位（NFR-06）
@router.get("/invitations/{invitation_id}", response_model=InvitationDetail, response_model_exclude_unset=True)
def get_invitation(invitation_id: int, user: CurrentUser = player, db: Session = Depends(get_db)):
    return service.get_detail(db, user, invitation_id)


@router.post("/invitations/{invitation_id}/join", response_model=JoinOut)
def join_invitation(
    invitation_id: int,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.join(db, user, invitation_id, now)


@router.delete("/invitations/{invitation_id}/join", status_code=204)
def leave_invitation(
    invitation_id: int,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    service.leave(db, user, invitation_id, now)
    return Response(status_code=204)


@router.post("/invitations/{invitation_id}/cancel", response_model=InvitationSummary)
def cancel_invitation(
    invitation_id: int,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.cancel(db, user, invitation_id, now)


@router.post("/invitations/{invitation_id}/attendance", response_model=AttendanceOut)
def confirm_attendance(
    invitation_id: int,
    body: AttendanceIn,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.confirm_attendance(db, user, invitation_id, body, now)


@router.patch("/invitations/{invitation_id}/participants/{user_id}/pay-status", response_model=ParticipantPayOut)
def set_participant_pay_status(
    invitation_id: int,
    user_id: int,
    body: ParticipantPayIn,
    user: CurrentUser = player,
    db: Session = Depends(get_db),
):
    return service.set_participant_pay_status(db, user, invitation_id, user_id, body.pay_status)


@router.post(
    "/admin/invitations/{invitation_id}/settle",
    response_model=SettleOut,
    dependencies=[Depends(require_roles("admin"))],
)
def settle_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return service.settle(db, invitation_id, now)
