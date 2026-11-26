"""壓力測試情境（任務 8，NFR-01：一般 API 在本機環境 95% 的請求在 500 ms 內完成）。

先用 stress/seed_stress.py 建資料，再用 locust 官方映像執行，見 stress/README.md。

- 球友（Player）：搜尋球場、看時段、邀約列表（含 GET /invitations，決議 21）與明細、我的預約與邀約；
  少量寫入：預約後馬上取消（大家搶同一個球場的時段）、報名後馬上退出
- 球場方（Owner）：我的球場、自己球場的預約、時段管理（status=all）
- 登入只在每個虛擬使用者開始時做一次（argon2 雜湊本來就慢，不讓它佔掉大部分請求）
- 業務上預期會發生的拒絕（搶輸時段、名額已滿、分級不符）算成功，因為那是正確的回應，不是錯誤
- 結束時檢查 NFR-01：全部請求的 p95 超過 500 ms、或錯誤率超過 1%，locust 的結束碼為 1
"""
import itertools
import os
import random
from datetime import datetime, timedelta, timezone

from locust import HttpUser, between, events, task

API = "/api/v1"
PASSWORD = "stress1234"
PLAYERS = int(os.getenv("STRESS_PLAYERS", "50"))
HOT_VENUE = "壓測羽球館 1"
P95_LIMIT_MS = 500
FAIL_RATIO_LIMIT = 0.01
TAIPEI = timezone(timedelta(hours=8))  # 不依賴容器裡的時區資料
# 桃園附近的幾個位置，帶座標搜尋用
SPOTS = [(24.9676, 121.1945), (24.9576, 121.2252), (24.9936, 121.3010), (25.0100, 121.2100)]
# 業務上預期的拒絕：搶輸時段、時段已關、名額滿、已報名、分級不符、邀約已截止
EXPECTED_CODES = {
    "SLOT_TAKEN", "SLOT_NOT_OPEN", "INVITATION_FULL", "ALREADY_JOINED",
    "LEVEL_NOT_ALLOWED", "INVITATION_CLOSED", "INVITATION_LOCKED",
}

_accounts = itertools.count()  # 每個虛擬球友輪流用不同帳號


def day(offset: int) -> str:
    return (datetime.now(TAIPEI).date() + timedelta(days=offset)).isoformat()


def _code(response) -> str | None:
    try:
        return response.json().get("code")
    except ValueError:
        return None


class StressUser(HttpUser):
    abstract = True
    wait_time = between(1, 3)  # 每個人每 1 到 3 秒操作一次
    account = ""

    def on_start(self):
        r = self.client.post(f"{API}/auth/login", json={"account": self.account, "password": PASSWORD},
                             name="POST /auth/login")
        r.raise_for_status()
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        items = self.client.get(f"{API}/venues", params={"q": "壓測", "page_size": 20},
                                name="GET /venues").json()["items"]
        if not items:
            raise RuntimeError("找不到壓測球場，請先執行 python -m stress.seed_stress")
        self.venue_ids = [v["id"] for v in items]
        self.hot_venue_id = next(v["id"] for v in items if v["name"] == HOT_VENUE)


class Player(StressUser):
    weight = 9

    def on_start(self):
        self.account = f"stress_p{next(_accounts) % PLAYERS + 1:03d}"
        super().on_start()
        self.level_ids = [lv["id"] for lv in self.client.get(f"{API}/levels", name="GET /levels").json()]
        self.invitation_ids: list[int] = []
        self.list_invitations()

    # ---- 球場與時段 ----

    @task(3)
    def search_venues(self):
        params = {"q": random.choice(["羽球", "壓測", "中壢"])} if random.random() < 0.5 else {}
        self.client.get(f"{API}/venues", params=params, name="GET /venues")

    @task(3)
    def search_venues_nearby(self):
        lat, lng = random.choice(SPOTS)
        self.client.get(f"{API}/venues", params={"lat": lat, "lng": lng}, name="GET /venues?lat&lng")

    @task(2)
    def venue_detail(self):
        self.client.get(f"{API}/venues/{random.choice(self.venue_ids)}", name="GET /venues/{id}")

    @task(3)
    def venue_slots(self):
        self.client.get(f"{API}/venues/{random.choice(self.venue_ids)}/slots",
                        params={"date": day(random.randint(1, 14))}, name="GET /venues/{id}/slots")

    # ---- 邀約 ----

    @task(4)
    def list_invitations(self):
        r = self.client.get(f"{API}/invitations", params={"page_size": 20}, name="GET /invitations")
        if r.ok:
            self.invitation_ids = [x["id"] for x in r.json()["items"]] or self.invitation_ids

    @task(2)
    def list_invitations_nearby(self):
        lat, lng = random.choice(SPOTS)
        self.client.get(f"{API}/invitations", params={"lat": lat, "lng": lng}, name="GET /invitations?lat&lng")

    @task(1)
    def list_invitations_filtered(self):
        params = {"date": day(random.randint(1, 14)), "level_id": random.choice(self.level_ids)}
        self.client.get(f"{API}/invitations", params=params, name="GET /invitations?date&level_id")

    @task(3)
    def invitation_detail(self):
        if self.invitation_ids:
            self.client.get(f"{API}/invitations/{random.choice(self.invitation_ids)}",
                            name="GET /invitations/{id}")

    # ---- 我的資料 ----

    @task(1)
    def my_reservations(self):
        self.client.get(f"{API}/me/reservations", name="GET /me/reservations")

    @task(1)
    def my_invitations(self):
        self.client.get(f"{API}/me/invitations", name="GET /me/invitations")

    @task(1)
    def me(self):
        self.client.get(f"{API}/me", name="GET /me")

    @task(1)
    def my_credit(self):
        self.client.get(f"{API}/me/credit", name="GET /me/credit")

    # ---- 寫入（NFR-03：大家搶同一個球場的時段、同一批邀約單的名額） ----

    @task(1)
    def book_and_cancel(self):
        # 4 天後以後的時段，取消不會落在 24 小時內，不會被扣分
        r = self.client.get(f"{API}/venues/{self.hot_venue_id}/slots", params={"date": day(random.randint(4, 6))},
                            name="GET /venues/{id}/slots")
        slots = r.json() if r.ok else []
        if not slots:
            return
        with self.client.post(f"{API}/reservations", json={"slot_id": random.choice(slots)["id"]},
                              name="POST /reservations", catch_response=True) as resp:
            if resp.status_code == 409 and _code(resp) in EXPECTED_CODES:
                resp.success()
                return
            if resp.status_code != 201:
                resp.failure(f"{resp.status_code} {_code(resp)}")
                return
            reservation_id = resp.json()["id"]
        self.client.delete(f"{API}/reservations/{reservation_id}", name="DELETE /reservations/{id}")

    @task(1)
    def join_and_leave(self):
        if not self.invitation_ids:
            return
        invitation_id = random.choice(self.invitation_ids)
        with self.client.post(f"{API}/invitations/{invitation_id}/join", name="POST /invitations/{id}/join",
                              catch_response=True) as resp:
            if resp.status_code in (403, 409) and _code(resp) in EXPECTED_CODES:
                resp.success()
                return
            if resp.status_code != 200:
                resp.failure(f"{resp.status_code} {_code(resp)}")
                return
        self.client.delete(f"{API}/invitations/{invitation_id}/join", name="DELETE /invitations/{id}/join")


class Owner(StressUser):
    weight = 1
    account = "stress_owner"

    @task(1)
    def my_venues(self):
        self.client.get(f"{API}/me/venues", name="GET /me/venues")

    @task(3)
    def venue_reservations(self):
        self.client.get(f"{API}/venue-owner/reservations", params={"venue_id": random.choice(self.venue_ids)},
                        name="GET /venue-owner/reservations")

    @task(2)
    def manage_slots(self):
        self.client.get(f"{API}/venues/{random.choice(self.venue_ids)}/slots",
                        params={"date": day(random.randint(1, 14)), "status": "all"},
                        name="GET /venues/{id}/slots?status=all")


@events.quitting.add_listener
def check_nfr01(environment, **_kwargs):
    """NFR-01：全部請求 p95 ≤ 500 ms；另外列出 p95 超過 500 ms 的端點，錯誤率超過 1% 也算失敗。"""
    total = environment.stats.total
    p95 = total.get_response_time_percentile(0.95)
    slow = sorted(
        (e.name, e.get_response_time_percentile(0.95))
        for e in environment.stats.entries.values()
        if e.get_response_time_percentile(0.95) > P95_LIMIT_MS
    )
    print(f"[NFR-01] 請求 {total.num_requests} 筆，失敗率 {total.fail_ratio:.2%}，整體 p95 {p95} ms（上限 {P95_LIMIT_MS} ms）")
    for name, value in slow:
        print(f"[NFR-01] p95 超過上限：{name} {value} ms")
    if p95 > P95_LIMIT_MS or total.fail_ratio > FAIL_RATIO_LIMIT:
        environment.process_exit_code = 1
