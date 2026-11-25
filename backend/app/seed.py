"""種子資料（docs/03 第 2 章）：五個分級、管理員、球場方、球友、球場、時段，以及幾場示範邀約。

用法：python -m app.seed（docker compose 啟動後端時會自動執行）
可以重複執行：
- 資料庫還沒有分級時，寫入全部種子資料（含示範預約與邀約）
- 每次執行都會把示範球場的時段補到「明天起 SLOT_DAYS 天」，開發庫放久了也有時段可預約；
  只往後補最後一天之後的日期，球場方在期間內刪掉或關閉的時段不會被補回來
"""
from datetime import date, time, timedelta

from sqlalchemy import func, select

# 先載入全部模型，寫入有外鍵的資料表時才找得到被參照的表
import app.auth.models  # noqa: F401
import app.invitations.models  # noqa: F401
import app.penalties.models  # noqa: F401
import app.reservations.models  # noqa: F401
import app.venues.models  # noqa: F401
from app.auth import service as auth_service
from app.auth.models import Level, User
from app.config import settings
from app.database import SessionLocal
from app.invitations.models import Invitation, Participation
from app.reservations.models import Reservation
from app.timeutil import slot_start_at, today_taipei
from app.venues.models import Court, TimeSlot, Venue

LEVELS = [
    ("新手", "剛開始接觸羽球", 1),
    ("初階", "能穩定對打", 2),
    ("中階", "具備基本戰術", 3),
    ("中高階", "攻守轉換熟練", 4),
    ("高階", "比賽等級", 5),
]

# (帳號, 密碼, 暱稱, 角色, 分級排序, 信譽, 狀態)；密碼只給開發與展示用。
# 帳號名稱不要改：E2E（frontend/e2e/helpers.ts）與補時段（_extend_demo_slots）會用到 admin、owner1。
USERS = [
    ("admin", "Admin2026", "揪拍管理員", "admin", None, 100, "active"),
    ("owner1", "Owner2026", "林老闆", "venue_owner", None, 100, "active"),
    ("owner2", "Owner2026", "新球場老闆", "venue_owner", None, 100, "pending"),  # 待審核，展示審核流程
    ("ann", "Shuttle2026", "小安", "player", 3, 100, "active"),
    ("bob", "Shuttle2026", "阿博", "player", 2, 100, "active"),
    ("cat", "Shuttle2026", "凱特", "player", 5, 100, "active"),
    ("dan", "Shuttle2026", "丹尼", "player", 1, 100, "active"),
    ("eve", "Shuttle2026", "小夏", "player", 2, 50, "active"),  # 信譽低於 60，展示 CREDIT_TOO_LOW
]

# (名稱, 地址, 緯度, 經度, 營業時間, 電話, 每個時段的價格)。名稱、地址、電話都是虛構的展示資料。
VENUES = [
    ("飛羽運動館", "桃園市中壢區青埔路二段 88 號", 24.9651, 121.1910, "08:00-22:00", "03-123-4567", 900),
    ("拍拍羽球場", "桃園市桃園區中正路 120 號", 25.0010, 121.2040, "09:00-23:00", "03-765-4321", 700),
    ("高手羽球館", "桃園市平鎮區中豐路 300 號", 24.9440, 121.2180, "10:00-22:00", "03-456-7890", 1200),
]

# 每個場地每天上架的時段
SLOT_TIMES = [(time(10, 0), time(12, 0)), (time(14, 0), time(16, 0)), (time(19, 0), time(21, 0))]
SLOT_DAYS = 14  # 從明天起上架幾天

# 示範邀約：(發起人帳號, 球場名稱, 場地編號, 距離今天幾天, 開始時間, 標題, 人數上限, 分級下限, 分級上限, 已報名的帳號)
# 已報名的人要在分級範圍內、信譽夠高，才像是真的走過報名流程。
DEMO_INVITATIONS = [
    ("ann", "飛羽運動館", "A1", 1, time(19, 0), "晚間零打", 8, 1, 5, ["bob", "dan"]),
    ("bob", "拍拍羽球場", "A2", 2, time(10, 0), "早場輕鬆打", 6, 1, 3, ["dan"]),
    ("cat", "飛羽運動館", "A2", 3, time(19, 0), "高手對打", 4, 4, 5, []),
]


def seed() -> tuple[bool, int]:
    """回傳（這次是否寫入全部種子資料, 補上的時段數）。"""
    with SessionLocal() as db:
        created = False
        if not db.scalar(select(func.count()).select_from(Level)):
            _seed_base(db)
            created = True
        added = _extend_demo_slots(db)
        if created:
            db.flush()
            _seed_demo_invitations(db)
        db.commit()
        return created, added


def _seed_base(db) -> None:
    """分級、使用者、球場與場地；時段由 _extend_demo_slots 建立。"""
    levels = {}
    for name, description, sort_order in LEVELS:
        levels[sort_order] = Level(name=name, description=description, sort_order=sort_order)
        db.add(levels[sort_order])
    db.flush()

    users = {}
    for account, password, nickname, role, level_order, credit, status in USERS:
        users[account] = User(
            account=account,
            password_hash=auth_service.hash_password(password),  # 決議 24
            nickname=nickname,
            role=role,
            level_id=levels[level_order].id if level_order else None,
            credit_score=credit,
            status=status,
        )
        db.add(users[account])
    db.flush()

    for name, address, lat, lng, open_hours, phone, _price in VENUES:
        venue = Venue(
            owner_id=users["owner1"].id, name=name, address=address,
            latitude=lat, longitude=lng, open_hours=open_hours, phone=phone,
        )
        db.add(venue)
        db.flush()
        for court_no, floor_type in (("A1", "木地板"), ("A2", "PU")):
            db.add(Court(venue_id=venue.id, court_no=court_no, floor_type=floor_type, status="active"))
    db.flush()


def _extend_demo_slots(db) -> int:
    """把 owner1 名下示範球場、開放中場地的時段補到明天起 SLOT_DAYS 天，回傳補上的數量。"""
    prices = {name: price for name, *_rest, price in VENUES}
    rows = db.execute(
        select(Court.id, Venue.name, func.max(TimeSlot.slot_date))
        .join(Venue, Court.venue_id == Venue.id)
        .join(User, Venue.owner_id == User.id)
        .outerjoin(TimeSlot, TimeSlot.court_id == Court.id)
        .where(User.account == "owner1", Venue.name.in_(prices), Court.status == "active")
        .group_by(Court.id, Venue.name)
    ).all()

    tomorrow = today_taipei() + timedelta(days=1)
    last_day = tomorrow + timedelta(days=SLOT_DAYS - 1)
    added = 0
    for court_id, venue_name, latest in rows:
        day = max(tomorrow, latest + timedelta(days=1)) if latest else tomorrow
        while day <= last_day:
            for start, end in SLOT_TIMES:
                db.add(TimeSlot(
                    court_id=court_id, slot_date=day, start_time=start, end_time=end,
                    price=prices[venue_name], status="open",
                ))
                added += 1
            day += timedelta(days=1)
    return added


def _seed_demo_invitations(db) -> None:
    """寫入幾場示範邀約，讓 demo 一打開就有內容：發起人的預約、邀約單、發起人與已報名者的參加紀錄。

    日期都從今天往後推，所以每次重建資料庫都是「明天、後天、三天後」。只在第一次寫入種子資料時執行。
    欄位的規則和 invitations.service.create 一致：預約記下當下價格、時段改為 booked、
    結算時間是開打前 settle_hours 小時、發起人自動有一筆參加紀錄。
    """
    users = {u.account: u for u in db.scalars(select(User))}
    levels = {lv.sort_order: lv.id for lv in db.scalars(select(Level))}
    today = today_taipei()

    for host, venue_name, court_no, days, start, title, max_players, min_level, max_level, joiners in DEMO_INVITATIONS:
        day: date = today + timedelta(days=days)
        slot = db.scalars(
            select(TimeSlot)
            .join(Court, TimeSlot.court_id == Court.id)
            .join(Venue, Court.venue_id == Venue.id)
            .where(
                Venue.name == venue_name, Court.court_no == court_no,
                TimeSlot.slot_date == day, TimeSlot.start_time == start, TimeSlot.status == "open",
            )
        ).one()

        reservation = Reservation(user_id=users[host].id, slot_id=slot.id, total_fee=slot.price)
        db.add(reservation)
        slot.status = "booked"
        db.flush()

        invitation = Invitation(
            reservation_id=reservation.id, title=title, max_players=max_players,
            min_level_id=levels[min_level], max_level_id=levels[max_level],
            settle_at=slot_start_at(day, start) - timedelta(hours=settings.settle_hours),
        )
        db.add(invitation)
        db.flush()

        for account in [host, *joiners]:
            db.add(Participation(invitation_id=invitation.id, user_id=users[account].id))
        db.flush()


if __name__ == "__main__":
    created, added = seed()
    print("種子資料已寫入：admin、owner1、owner2、ann、bob、cat、dan、eve，並建立示範邀約" if created else "資料庫已有資料，略過種子資料")
    if added:
        print(f"示範球場補上 {added} 個時段")
