from fastapi import FastAPI

from app.auth.router import router as auth_router
from app.errors import register_error_handlers
from app.invitations.router import router as invitations_router
from app.reservations.router import router as reservations_router
from app.venues.router import router as venues_router

app = FastAPI(title="羽球零打預約平台 API", version="0.1.0")
register_error_handlers(app)

API_PREFIX = "/api/v1"
for r in (auth_router, venues_router, reservations_router, invitations_router):
    app.include_router(r, prefix=API_PREFIX)
# penalties 沒有自己的端點（信譽紀錄由 auth 的 GET /me/credit 呼叫 penalties.service）


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
