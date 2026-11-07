from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("total_fee >= 0", name="ck_reservations_fee"),
        CheckConstraint("pay_status IN ('unpaid','paid')", name="ck_reservations_pay"),
        CheckConstraint(
            "status IN ('active','cancelled','completed','no_show')", name="ck_reservations_status"
        ),
        # 同一時段只能有一筆有效預約：資料庫層的最後防線（BR-01）
        Index(
            "uq_reservation_slot_live",
            "slot_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    slot_id: Mapped[int] = mapped_column(ForeignKey("time_slots.id"))
    total_fee: Mapped[int] = mapped_column(Integer)
    pay_status: Mapped[str] = mapped_column(String(20), default="unpaid", server_default="unpaid")
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
