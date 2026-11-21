from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Penalty(Base):
    __tablename__ = "penalties"
    __table_args__ = (
        CheckConstraint(
            "type IN ('participant_no_show','host_no_show','late_cancel','admin_adjust')",
            name="ck_penalties_type",
        ),
        # 同一事件同一人只扣一次（admin_adjust 除外）；對應 docs/03 的 uq_penalty_once
        Index(
            "uq_penalty_once",
            "user_id",
            "type",
            text("COALESCE(invitation_id, 0)"),
            text("COALESCE(reservation_id, 0)"),
            unique=True,
            postgresql_where=text("type <> 'admin_adjust'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    invitation_id: Mapped[int | None] = mapped_column(ForeignKey("invitations.id"))
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservations.id"))
    type: Mapped[str] = mapped_column(String(30))
    # 分數變動值：扣分存負數（如 -10），admin_adjust 可正可負（docs/03）
    points: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(200))  # 只有 admin_adjust 填寫
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
