"""统一错误格式（契约 §1.4）。

所有非 2xx 响应都是 `{"code", "message", "details"}`：
- code 给程序判断，message 是可直接展示的中文
- FastAPI 自带的 422 校验错误也转成这个格式，details 放字段级错误

业务代码只 `raise AppError(...)`，不要 `raise HTTPException`；
存储过程用 `RAISE EXCEPTION 'CODE'` 报错，由 map_db_error() 翻译。
"""
import logging
import uuid
from contextvars import ContextVar

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("lailcs.error")

# 当前请求的 trace id：只进日志和响应头，不进响应体（契约没这个字段）
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


# ---- 常用错误的快捷构造 -------------------------------------------------
def not_found(what: str = "资源") -> AppError:
    return AppError(404, "NOT_FOUND", f"{what}不存在")


def forbidden(message: str = "无权限执行此操作") -> AppError:
    return AppError(403, "FORBIDDEN", message)


def state_invalid(status: str) -> AppError:
    return AppError(409, "TASK_STATE_INVALID", f"当前任务状态({status})不允许此操作")


def version_conflict() -> AppError:
    return AppError(409, "VERSION_CONFLICT", "数据已被他人修改，请刷新后重试")


def validation_error(message: str = "参数校验失败", details=None) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, details)


def geometry_invalid(message: str = "几何图形不合法") -> AppError:
    return AppError(422, "GEOMETRY_INVALID", message)


def task_name_duplicated() -> AppError:
    return AppError(409, "TASK_NAME_DUPLICATED", "任务名已存在")


def username_taken() -> AppError:
    return AppError(409, "USERNAME_TAKEN", "用户名已被占用")


def image_limit_exceeded(limit: int) -> AppError:
    return AppError(400, "IMAGE_LIMIT_EXCEEDED", f"单任务影像不能超过 {limit} 张")


def image_too_large(limit_mb: int) -> AppError:
    return AppError(413, "IMAGE_TOO_LARGE", f"单个影像不能超过 {limit_mb} MB")


def auth_invalid_credentials(message: str = "用户名或密码错误") -> AppError:
    return AppError(401, "AUTH_INVALID_CREDENTIALS", message)


def auth_token_invalid(message: str = "登录已失效，请重新登录") -> AppError:
    return AppError(401, "AUTH_TOKEN_INVALID", message)


def inference_unavailable(message: str = "推理服务暂时不可用") -> AppError:
    return AppError(503, "INFERENCE_UNAVAILABLE", message)


# ---- 存储过程错误翻译 ---------------------------------------------------
_DB_CODES: dict[str, tuple[int, str, str]] = {
    "VERSION_CONFLICT": (409, "VERSION_CONFLICT", "数据已被他人修改，请刷新后重试"),
    "GEOMETRY_INVALID": (422, "GEOMETRY_INVALID", "几何图形不合法"),
    "NOT_FOUND": (404, "NOT_FOUND", "资源不存在"),
    "VALIDATION_ERROR": (422, "VALIDATION_ERROR", "参数校验失败"),
}


def map_db_error(e: DBAPIError) -> AppError:
    """把 `RAISE EXCEPTION 'CODE'` 翻译成 AppError；不认识的继续抛。"""
    diag = getattr(getattr(e, "orig", None), "diag", None)
    msg = (getattr(diag, "message_primary", "") or "").strip()
    # 兼容 `RAISE EXCEPTION 'NOT_FOUND'` 被加上下文的情况，取第一行第一个词
    code = msg.split(":")[0].split()[0] if msg else ""
    if code in _DB_CODES:
        status, real_code, text = _DB_CODES[code]
        return AppError(status, real_code, text)
    raise e


# ---- 全局 handler -------------------------------------------------------
def _body(code: str, message: str, details=None) -> dict:
    return {"code": code, "message": message, "details": details}


def register_handlers(app) -> None:
    @app.middleware("http")
    async def _request_id(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request_id_var.set(rid)
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error rid=%s %s %s", rid, request.method, request.url.path)
            raise
        response.headers["X-Request-ID"] = rid
        return response

    @app.exception_handler(AppError)
    async def _app_error(_: Request, e: AppError):
        return JSONResponse(_body(e.code, e.message, e.details), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, e: RequestValidationError):
        details = [
            {"field": ".".join(str(x) for x in err["loc"][1:]) or "body", "message": err["msg"]}
            for err in e.errors()
        ]
        return JSONResponse(_body("VALIDATION_ERROR", "参数校验失败", details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, e: StarletteHTTPException):
        # FastAPI 自己抛的 404/405 也统一格式
        code = "NOT_FOUND" if e.status_code == 404 else (
            "FORBIDDEN" if e.status_code == 403 else (
                "AUTH_TOKEN_INVALID" if e.status_code == 401 else "INTERNAL_ERROR"
            )
        )
        return JSONResponse(_body(code, str(e.detail)), status_code=e.status_code)

    @app.exception_handler(Exception)
    async def _unknown_error(_: Request, e: Exception):
        logger.exception("unhandled")
        return JSONResponse(_body("INTERNAL_ERROR", "服务器内部错误"), status_code=500)
