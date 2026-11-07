from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint("max_players BETWEEN 2 AND 20", name="ck_invitations_players"),
        CheckConstraint(
            "status IN ('open','locked','completed','cancelled')", name="ck_invitations_status"
        ),
        Index("ix_invitations_status_settle", "status", "settle_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(ForeignKey("reservations.id"), unique=True)
    title: Mapped[str] = mapped_column(String(50))
    max_players: Mapped[int] = mapped_column(Integer)
    min_level_id: Mapped[int] = mapped_column(ForeignKey("levels.id"))
    max_level_id: Mapped[int] = mapped_column(ForeignKey("levels.id"))
    settle_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_headcount: Mapped[int | None] = mapped_column(Integer)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Participation(Base):
    __tablename__ = "participations"
    __table_args__ = (
        UniqueConstraint("invitation_id", "user_id", name="uq_participation_once"),
        CheckConstraint(
            "attend_status IN ('registered','attended','no_show')", name="ck_participations_attend"
        ),
        CheckConstraint("pay_status IN ('unpaid','paid')", name="ck_participations_pay"),
        Index("ix_participations_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invitation_id: Mapped[int] = mapped_column(ForeignKey("invitations.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attend_status: Mapped[str] = mapped_column(
        String(20), default="registered", server_default="registered"
    )
    pay_status: Mapped[str] = mapped_column(String(20), default="unpaid", server_default="unpaid")
