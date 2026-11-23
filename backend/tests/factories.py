"""測試資料工廠（成員 3）：直接用 ORM 建資料，建完就 commit。"""
from datetime import date, time, timedelta

from sqlalchemy.orm import Session

from app.auth.models import User
from app.invitations.models import Invitation, Participation
from app.reservations.models import Reservation
from app.timeutil import slot_start_at, today_taipei
from app.venues.models import Court, TimeSlot, Venue


def make_user(db: Session, account: str, role: str = "player", level_id: int | None = 3,
              credit: int = 100, status: str = "active") -> User:
    user = User(
        account=account, password_hash="x", nickname=account.capitalize(), role=role,
        level_id=level_id if role == "player" else None, credit_score=credit, status=status,
    )
    db.add(user)
    db.commit()
    return user


def make_venue(db: Session, owner: User, name: str = "示範羽球館", address: str = "桃園市示範路 1 號",
               latitude: float = 24.9651, longitude: float = 121.1910) -> Venue:
    venue = Venue(owner_id=owner.id, name=name, address=address, latitude=latitude, longitude=longitude)
    db.add(venue)
    db.commit()
    return venue


def make_court(db: Session, venue: Venue, court_no: str = "A1", status: str = "active") -> Court:
    court = Court(venue_id=venue.id, court_no=court_no, status=status)
    db.add(court)
    db.commit()
    return court


def make_slot(db: Session, court: Court, day: date | None = None, start: time = time(19, 0),
              end: time = time(21, 0), price: int = 1200, status: str = "open") -> TimeSlot:
    """預設是 10 天後 19:00 到 21:00 的開放時段。"""
    slot = TimeSlot(
        court_id=court.id, slot_date=day or today_taipei() + timedelta(days=10),
        start_time=start, end_time=end, price=price, status=status,
    )
    db.add(slot)
    db.commit()
    return slot


def make_reservation(db: Session, user: User, slot: TimeSlot, status: str = "active") -> Reservation:
    """直接寫入一筆預約（不經過 reservations.service），有效預約會把時段改為 booked。"""
    reservation = Reservation(user_id=user.id, slot_id=slot.id, total_fee=slot.price, status=status)
    if status != "cancelled":
        slot.status = "booked"
    db.add(reservation)
    db.commit()
    return reservation


def make_invitation(db: Session, reservation: Reservation, status: str = "open") -> Invitation:
    """直接寫入一張邀約單與發起人的參加紀錄（真實作是成員 4 的 invitations.service）。"""
    slot = db.get(TimeSlot, reservation.slot_id)
    invitation = Invitation(
        reservation_id=reservation.id, title="測試零打", max_players=8, min_level_id=1, max_level_id=5,
        settle_at=slot_start_at(slot.slot_date, slot.start_time) - timedelta(hours=2), status=status,
    )
    db.add(invitation)
    db.flush()
    db.add(Participation(invitation_id=invitation.id, user_id=reservation.user_id))
    db.commit()
    return invitation
