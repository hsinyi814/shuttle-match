from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.schemas import (
    CreditAdjustIn, CreditOut, LevelIn, LevelOut, LoginIn, LoginOut, MeUpdate,
    RegisterIn, UserOut, UserStatusIn,
)
from app.database import get_db
from app.deps import CurrentUser, get_current_user, require_roles
from app.schemas_common import Page

router = APIRouter(tags=["auth"])
admin_only = Depends(require_roles("admin"))


@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    return service.register(db, body)


@router.post("/auth/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    return service.login(db, body)


@router.get("/levels", response_model=list[LevelOut])
def list_levels(db: Session = Depends(get_db)):
    return service.list_levels(db)


@router.get("/me", response_model=UserOut)
def get_me(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.get_me(db, user)


@router.put("/me", response_model=UserOut)
def update_me(
    body: MeUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.update_me(db, user, body)


@router.get("/me/credit", response_model=CreditOut)
def get_credit(user: CurrentUser = Depends(require_roles("player"))):
    return service.get_credit(user)


@router.get("/admin/users", response_model=Page[UserOut], dependencies=[admin_only])
def list_users(
    role: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return service.list_users(role, status, q)


@router.put("/admin/users/{user_id}/status", response_model=UserOut, dependencies=[admin_only])
def set_user_status(user_id: int, body: UserStatusIn):
    return service.set_user_status(user_id, body.status)


@router.post("/admin/users/{user_id}/credit-adjust", response_model=UserOut, dependencies=[admin_only])
def adjust_credit(user_id: int, body: CreditAdjustIn):
    return service.adjust_credit(user_id, body.delta, body.reason)


@router.post("/admin/levels", response_model=LevelOut, status_code=201, dependencies=[admin_only])
def create_level(body: LevelIn):
    return service.create_level(body)


@router.put("/admin/levels/{level_id}", response_model=LevelOut, dependencies=[admin_only])
def update_level(level_id: int, body: LevelIn):
    return service.update_level(level_id, body)


@router.delete("/admin/levels/{level_id}", status_code=204, dependencies=[admin_only])
def delete_level(level_id: int):
    service.delete_level(level_id)
    return Response(status_code=204)
