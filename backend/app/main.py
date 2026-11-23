from contextlib import asynccontextmanager

from fastapi import FastAPI

# 載入全部 model，讓 SQLAlchemy 的 metadata 認得每張表，外鍵（例如 invitations.reservation_id）才能解析。
# 和 migrations/env.py 的寫法相同；只是登記表，不代表模組之間可以直接讀對方的表。
import app.auth.models  # noqa: F401
import app.venues.models  # noqa: F401
import app.reservations.models  # noqa: F401
import app.invitations.models  # noqa: F401
import app.penalties.models  # noqa: F401
from app import scheduler
from app.auth.router import router as auth_router
from app.config import settings
from app.errors import register_error_handlers
from app.invitations.router import router as invitations_router
from app.reservations.router import router as reservations_router
from app.venues.router import router as venues_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 結算排程（UC-13）；測試用 TestClient(app) 不會觸發 lifespan，所以不會啟動
    if settings.scheduler_enabled:
        scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="羽球零打預約平台 API", version="0.1.0", lifespan=lifespan)
register_error_handlers(app)

API_PREFIX = "/api/v1"
for r in (auth_router, venues_router, reservations_router, invitations_router):
    app.include_router(r, prefix=API_PREFIX)
# penalties 沒有自己的端點（信譽紀錄由 auth 的 GET /me/credit 呼叫 penalties.service）


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
