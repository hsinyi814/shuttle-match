"""統一錯誤格式：{code, message, details}。錯誤碼見 docs/04 第 2 章。"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# code -> (HTTP 狀態, 預設訊息)
ERRORS: dict[str, tuple[int, str]] = {
    "AUTH_REQUIRED": (401, "請先登入"),
    "INVALID_CREDENTIALS": (401, "帳號或密碼錯誤"),
    "ACCOUNT_EXISTS": (409, "帳號已被註冊"),
    "ACCOUNT_PENDING": (403, "球場方帳號尚未通過審核"),
    "ACCOUNT_SUSPENDED": (403, "帳號已被停權"),
    "FORBIDDEN": (403, "沒有權限"),
    "CREDIT_TOO_LOW": (403, "信譽分數過低，不可預約或報名"),
    "NOT_FOUND": (404, "資源不存在"),
    "VALIDATION_ERROR": (422, "輸入格式或值不符"),
    "COURT_NO_EXISTS": (409, "同一球場內的場地編號重複"),
    "COURT_CLOSED": (409, "場地已關閉，不可新增或開放時段"),
    "SLOT_EXISTS": (409, "同一場地、日期與開始時間的時段已存在"),
    "HAS_RESERVATION_HISTORY": (409, "曾有預約紀錄，不可刪除，只能關閉"),
    "SLOT_TAKEN": (409, "這個時段已經被預約"),
    "SLOT_NOT_OPEN": (409, "時段未開放或已關閉"),
    "RESERVATION_NOT_ACTIVE": (409, "預約不是有效狀態"),
    "RESERVATION_HAS_LOCKED_INVITATION": (409, "邀約單已鎖定，不可取消預約"),
    "INVITATION_EXISTS": (409, "該預約已發起過邀約單"),
    "INVITATION_TOO_LATE": (409, "已過結算時間，不可發起"),
    "INVITATION_CLOSED": (409, "邀約單不是開放報名狀態"),
    "INVITATION_FULL": (409, "人數已額滿"),
    "ALREADY_JOINED": (409, "已經報名"),
    "LEVEL_NOT_ALLOWED": (403, "分級不在邀約單接受的範圍"),
    "HOST_CANNOT_LEAVE": (409, "發起人不能退出，只能取消邀約單"),
    "INVITATION_LOCKED": (409, "邀約單已鎖定，不可退出或取消"),
    "ATTENDANCE_NOT_ALLOWED_YET": (409, "尚未到可確認出席的時間或狀態不符"),
    "ALREADY_CONFIRMED": (409, "出席或到場已經確認過"),
    "LEVEL_EXISTS": (409, "分級名稱或排序重複"),
    "LEVEL_IN_USE": (409, "分級仍被使用者或邀約單使用，不可刪除"),
}


class AppError(Exception):
    def __init__(self, code: str, message: str | None = None, details: dict | None = None):
        status, default_message = ERRORS[code]
        self.code = code
        self.status = status
        self.message = message or default_message
        self.details = details or {}
        super().__init__(self.message)


def _body(code: str, message: str, details: dict | None = None) -> dict:
    return {"code": code, "message": message, "details": details or {}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
            for e in exc.errors()
        ]
        return JSONResponse(
            _body("VALIDATION_ERROR", ERRORS["VALIDATION_ERROR"][1], {"fields": fields}),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = {401: "AUTH_REQUIRED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(exc.status_code)
        if code:
            return JSONResponse(_body(code, ERRORS[code][1]), status_code=exc.status_code)
        return JSONResponse(_body("HTTP_ERROR", str(exc.detail)), status_code=exc.status_code)
