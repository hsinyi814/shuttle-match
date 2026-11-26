"""壓力測試資料（任務 8，NFR-01、03）：球友、球場方、球場與時段，加上一批開放中的邀約單。

用法（在後端容器裡執行，見 stress/README.md）：
    docker compose exec backend python -m stress.seed_stress
    docker compose exec backend python -m stress.seed_stress --players 50 --invitations 300

- 帳號都以 stress_ 開頭，球場名稱都以「壓測」開頭，和種子資料分開；已經建過就不再建
- 球場、場地、時段直接寫表（和 app/seed.py 相同）；預約、邀約、報名走 service，業務規則與交易都照正式流程
- 時段從明天起 14 天；邀約單只用第 2 到 5 個球場，第 1 個球場留給 locust 的「預約後取消」搶同一批時段
- 亂數固定種子，同樣參數每次建出的資料相同
"""
import argparse
import random
from datetime import time, timedelta

from sqlalchemy import select

# 先載入全部模型，寫入有外鍵的資料表時才找得到被參照的表
import app.auth.models  # noqa: F401
import app.invitations.models  # noqa: F401
import app.penalties.models  # noqa: F401
import app.reservations.models  # noqa: F401
import app.venues.models  # noqa: F401
from app.auth import service as auth_service
from app.auth.models import Level, User
from app.database import SessionLocal
from app.deps import CurrentUser
from app.invitations import service as invitations_service
from app.invitations.schemas import InvitationCreate
from app.reservations import service as reservations_service
from app.timeutil import now_taipei, today_taipei
from app.venues.models import Court, TimeSlot, Venue

PASSWORD = "stress1234"  # 只給本機壓測用
OWNER = "stress_owner"
HOT_VENUE = "壓測羽球館 1"
# (名稱, 地址, 緯度, 經度, 每個時段的價格)；散在桃園，帶座標搜尋時距離不同
VENUES = [
    (HOT_VENUE, "桃園市中壢區壓測路 1 號", 24.9576, 121.2252, 800),
    ("壓測羽球館 2", "桃園市中壢區壓測路 2 號", 24.9651, 121.1910, 1000),
    ("壓測羽球館 3", "桃園市桃園區壓測路 3 號", 24.9936, 121.3010, 1200),
    ("壓測羽球館 4", "桃園市大園區壓測路 4 號", 25.0010, 121.2040, 900),
    ("壓測羽球館 5", "桃園市平鎮區壓測路 5 號", 24.9447, 121.2180, 600),
]
COURTS = ["A1", "A2", "B1", "B2"]
SLOT_TIMES = [(time(h, 0), time(h + 2, 0)) for h in range(8, 22, 2)]  # 08:00 到 22:00，每段 2 小時
SLOT_DAYS = 14


def _player_account(n: int) -> str:
    return f"stress_p{n:03d}"


def seed_stress(players: int, invitations: int, rng_seed: int = 42) -> dict:
    rng = random.Random(rng_seed)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.account == OWNER)) is not None:
            raise SystemExit("壓測資料已經存在（有 stress_owner），略過；要重建請先 docker compose down -v")
        levels = {lv.sort_order: lv.id for lv in db.scalars(select(Level))}
        if not levels:
            raise SystemExit("資料庫還沒有分級，請先執行 python -m app.seed")

        password_hash = auth_service.hash_password(PASSWORD)  # 全部帳號同一組密碼，只算一次雜湊
        owner = User(account=OWNER, password_hash=password_hash, nickname="壓測球場方",
                     role="venue_owner", credit_score=100, status="active")
        db.add(owner)
        # 分級平均分到 1 到 5，邀約單的分級範圍才有人符合、也有人不符合
        users = [
            User(account=_player_account(n), password_hash=password_hash, nickname=f"壓測球友{n:03d}",
                 role="player", level_id=levels[(n - 1) % 5 + 1], credit_score=100, status="active")
            for n in range(1, players + 1)
        ]
        db.add_all(users)
        db.flush()

        # service 每次 commit 都會讓 ORM 物件過期，之後只用這裡先取出的值，不再回頭讀物件
        players_info = [  # (CurrentUser, 分級 sort_order)
            (CurrentUser(id=u.id, nickname=u.nickname, role="player"), (n - 1) % 5 + 1)
            for n, u in enumerate(users, start=1)
        ]
        pool = []  # 給邀約單用的時段：(日期, 開始時間, 場地 id, 時段 id)
        slot_count = 0
        tomorrow = today_taipei() + timedelta(days=1)
        for name, address, lat, lng, price in VENUES:
            venue = Venue(owner_id=owner.id, name=name, address=address, latitude=lat, longitude=lng,
                          open_hours="08:00-22:00", phone="03-0000000")
            db.add(venue)
            db.flush()
            for court_no in COURTS:
                court = Court(venue_id=venue.id, court_no=court_no, floor_type="PU", status="active")
                db.add(court)
                db.flush()
                slots = [
                    TimeSlot(court_id=court.id, slot_date=tomorrow + timedelta(days=d),
                             start_time=start, end_time=end, price=price, status="open")
                    for d in range(SLOT_DAYS) for start, end in SLOT_TIMES
                ]
                db.add_all(slots)
                db.flush()
                slot_count += len(slots)
                if name != HOT_VENUE:
                    pool += [(s.slot_date, s.start_time, court.id, s.id) for s in slots]
        db.commit()

        # 邀約單：依日期、時間輪流分到第 2 到 5 個球場的時段，開打日期平均散在 14 天
        pool.sort()
        if invitations > len(pool):
            raise SystemExit(f"邀約單最多 {len(pool)} 張")
        step = len(pool) / invitations
        chosen = [pool[int(i * step)][-1] for i in range(invitations)]

        now = now_taipei()
        joins = 0
        for i, slot_id in enumerate(chosen):
            host, _ = players_info[i % players]
            reservation = reservations_service.create(db, host, slot_id, now)
            lo = rng.randint(1, 3)
            hi = rng.randint(lo, 5)
            max_players = rng.randint(4, 12)
            inv = invitations_service.create(
                db, host,
                InvitationCreate(reservation_id=reservation["id"], title=f"壓測零打 {i + 1:03d}",
                                 max_players=max_players, min_level_id=levels[lo], max_level_id=levels[hi]),
                now,
            )
            # 先報名一部分（發起人加上報名的人最多 max_players - 1），至少留 1 個名額給 locust 的報名與退出
            eligible = [p for p, sort in players_info if p.id != host.id and lo <= sort <= hi]
            for p in rng.sample(eligible, min(len(eligible), rng.randint(0, max_players - 2))):
                invitations_service.join(db, p, inv["id"], now)
                joins += 1

    return {"players": players, "venues": len(VENUES), "slots": slot_count,
            "invitations": invitations, "joins": joins}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="建立壓力測試資料")
    parser.add_argument("--players", type=int, default=50)
    parser.add_argument("--invitations", type=int, default=300)
    args = parser.parse_args()
    r = seed_stress(args.players, args.invitations)
    print(f"壓測資料已建立：球友 {r['players']} 位（stress_p001 起，密碼 {PASSWORD}）、球場方 {OWNER}、"
          f"球場 {r['venues']} 個、時段 {r['slots']} 個、開放中的邀約單 {r['invitations']} 張、報名 {r['joins']} 筆")
