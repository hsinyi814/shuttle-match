"""種子資料（docs/03 第 2 章）：五個分級、管理員、球場方、球友、示範球場與時段。

用法：python -m app.seed（docker compose 啟動後端時會自動執行）
可以重複執行：
- 資料庫還沒有分級時，寫入全部種子資料
- 每次執行都會把示範球場的時段補到「明天起 SLOT_DAYS 天」，開發庫放久了也有時段可預約；
  只往後補最後一天之後的日期，球場方在期間內刪掉或關閉的時段不會被補回來
"""
from datetime import time, timedelta

from sqlalchemy import func, select

# 先載入全部模型，寫入有外鍵的資料表時才找得到被參照的表
import app.auth.models  # noqa: F401
import app.invitations.models  # noqa: F401
import app.penalties.models  # noqa: F401
import app.reservations.models  # noqa: F401
import app.venues.models  # noqa: F401
from app.auth import service as auth_service
from app.auth.models import Level, User
from app.database import SessionLocal
from app.timeutil import today_taipei
from app.venues.models import Court, TimeSlot, Venue

LEVELS = [
    ("新手", "剛開始接觸羽球", 1),
    ("初階", "能穩定對打", 2),
    ("中階", "具備基本戰術", 3),
    ("中高階", "攻守轉換熟練", 4),
    ("高階", "比賽等級", 5),
]

# (帳號, 密碼, 暱稱, 角色, 分級排序, 信譽, 狀態)
# 順序決定 id，不要隨意調換：JWT 合併前 app/deps.py 的假登入固定用 id 1（admin）、
# 2（venue_owner）、7（player），所以 id 7 的 dan 必須是可以預約的一般球友。
USERS = [
    ("admin", "admin1234", "管理員", "admin", None, 100, "active"),
    ("owner1", "owner1234", "示範球場方", "venue_owner", None, 100, "active"),
    ("owner2", "owner1234", "待審核球場方", "venue_owner", None, 100, "pending"),
    ("ann", "player1234", "Ann", "player", 3, 100, "active"),
    ("bob", "player1234", "Bob", "player", 2, 100, "active"),
    ("cat", "player1234", "Cat", "player", 5, 100, "active"),
    ("dan", "player1234", "Dan", "player", 1, 100, "active"),
    ("eve", "player1234", "Eve", "player", 2, 50, "active"),  # 信譽低於 60，展示 CREDIT_TOO_LOW
]

# (名稱, 地址, 緯度, 經度, 營業時間, 電話, 每個時段的價格)
VENUES = [
    ("示範羽球館", "桃園市示範路 1 號", 24.9651, 121.1910, "09:00-22:00", "03-1234567", 1200),
    ("青埔羽球中心", "桃園市中壢區青埔路 88 號", 25.0010, 121.2040, "08:00-23:00", "03-7654321", 800),
]

SLOT_TIMES = [(time(19, 0), time(21, 0)), (time(21, 0), time(22, 0))]
SLOT_DAYS = 14  # 從明天起上架幾天


def _hash_password(password: str) -> str:
    """用 auth 模組的雜湊函式（成員 4 的 JWT PR 提供）；還沒合併時存一個不能登入的值。"""
    hash_password = getattr(auth_service, "hash_password", None)
    return hash_password(password) if hash_password else "!not-a-hash"


def seed() -> tuple[bool, int]:
    """回傳（這次是否寫入全部種子資料, 補上的時段數）。"""
    with SessionLocal() as db:
        created = False
        if not db.scalar(select(func.count()).select_from(Level)):
            _seed_base(db)
            created = True
        added = _extend_demo_slots(db)
        db.commit()
        return created, added


def _seed_base(db) -> None:
    """分級、使用者、示範球場與場地；時段由 _extend_demo_slots 建立。"""
    levels = {}
    for name, description, sort_order in LEVELS:
        levels[sort_order] = Level(name=name, description=description, sort_order=sort_order)
        db.add(levels[sort_order])
    db.flush()

    users = {}
    for account, password, nickname, role, level_order, credit, status in USERS:
        users[account] = User(
            account=account,
            password_hash=_hash_password(password),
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


if __name__ == "__main__":
    created, added = seed()
    print("種子資料已寫入：admin、owner1、owner2、ann、bob、cat、dan、eve" if created else "資料庫已有資料，略過種子資料")
    if added:
        print(f"示範球場補上 {added} 個時段")
