"""统一的 HTTP 错误映射；响应和日志不包含请求值或数据库异常细节。"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.schemas.common import ErrorEnvelope, ErrorItem, ValidationErrorData

ERROR_MESSAGES: dict[int, str] = {
    400: "请求参数无效",
    401: "需要登录",
    403: "权限不足",
    404: "资源不存在",
    405: "请求方法不支持",
    409: "数据冲突",
    413: "请求内容过大",
    415: "请求内容类型不支持",
    429: "请求过于频繁",
    500: "服务内部错误",
    503: "服务暂不可用",
    507: "存储空间不足",
}
API_ERROR_STATUSES = frozenset(ERROR_MESSAGES)
_SAFE_ERROR_HEADERS = frozenset({"allow", "retry-after", "www-authenticate"})
_VALIDATION_MESSAGES = {
    "missing": "该字段为必填项",
    "extra_forbidden": "包含未允许的字段",
    "greater_than": "数值超出允许范围",
    "greater_than_equal": "数值低于允许范围",
    "less_than": "数值低于允许范围",
    "less_than_equal": "数值超出允许范围",
    "string_too_short": "文本长度不足",
    "string_too_long": "文本长度超出限制",
    "int_parsing": "必须为有效整数",
    "float_parsing": "必须为有效数字",
    "bool_parsing": "必须为有效布尔值",
}


class ApiError(Exception):
    """可安全映射到已冻结 HTTP 状态的预期业务错误。"""

    def __init__(
        self,
        status_code: int,
        *,
        message: str | None = None,
        errors: list[ErrorItem] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        if status_code not in API_ERROR_STATUSES:
            raise ValueError("unsupported API error status")
        self.status_code = status_code
        # 仅接受服务端固定业务提示；调用方不得传入请求值或底层异常。
        self.message = ERROR_MESSAGES[status_code] if message is None else message
        self.errors = errors
        self.headers = dict(headers or {})
        super().__init__(self.message)


def _safe_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    if not headers:
        return {}
    result: dict[str, str] = {}
    for name, value in headers.items():
        key = name.lower()
        if key in _SAFE_ERROR_HEADERS and "\r" not in value and "\n" not in value:
            result[name] = value
    return result


def _error_response(
    status_code: int,
    *,
    message: str | None = None,
    data: ValidationErrorData | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    status = status_code if status_code in API_ERROR_STATUSES else 500
    envelope = ErrorEnvelope(
        code=status,
        message=message or ERROR_MESSAGES[status],
        data=data,
    )
    return JSONResponse(
        status_code=status,
        content=envelope.model_dump(mode="json", by_alias=True),
        headers=_safe_headers(headers),
    )


def _camel_case(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in tail)


def _error_field(location: tuple[Any, ...]) -> str:
    parts = list(location)
    if parts and parts[0] in {"body", "query", "path", "header", "cookie"}:
        parts.pop(0)
    if not parts:
        return "$"
    formatted: list[str] = []
    for part in parts:
        if isinstance(part, int):
            formatted[-1] = f"{formatted[-1]}[{part}]" if formatted else f"[{part}]"
        else:
            formatted.append(_camel_case(str(part)))
    return ".".join(formatted)


def _validation_data(exception: RequestValidationError) -> ValidationErrorData:
    errors = [
        ErrorItem(
            field=_error_field(tuple(error.get("loc", ()))),
            message=_VALIDATION_MESSAGES.get(str(error.get("type")), "字段格式无效"),
        )
        for error in exception.errors()
    ]
    return ValidationErrorData(errors=errors)


def _is_sqlite_busy(exception: OperationalError) -> bool:
    original = exception.orig
    code = getattr(original, "sqlite_errorcode", None)
    if isinstance(code, int) and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
        return True
    # Older Python SQLite wrappers may omit sqlite_errorcode; recognize only SQLite's
    # fixed lock phrases and never return the underlying message to the caller.
    if isinstance(original, sqlite3.OperationalError):
        message = str(original).lower()
        return message in {
            "database is locked",
            "database table is locked",
            "database is busy",
            "database table is locked: database is busy",
        }
    return False


def _is_sqlite_full(exception: OperationalError) -> bool:
    original = exception.orig
    code = getattr(original, "sqlite_errorcode", None)
    if isinstance(code, int) and (code & 0xFF) == sqlite3.SQLITE_FULL:
        return True
    return isinstance(original, sqlite3.OperationalError) and str(original).lower() in {
        "database or disk is full",
    }


def install_exception_handlers(application: FastAPI) -> None:
    logger = logging.getLogger("joyfit.api")

    @application.middleware("http")
    async def unexpected_error_boundary(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        try:
            return await call_next(request)
        except Exception:
            # Catch outside ExceptionMiddleware so the ASGI server cannot log a raw
            # exception traceback or its SQL/parameters after the response is sent.
            logger.error("未预期的服务错误；返回安全通用错误")
            return _error_response(500)

    @application.exception_handler(ApiError)
    async def api_error_handler(request: Request, exception: ApiError) -> JSONResponse:
        data = (
            ValidationErrorData(errors=exception.errors) if exception.errors is not None else None
        )
        return _error_response(
            exception.status_code,
            message=exception.message,
            data=data,
            headers=exception.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_handler(
        request: Request, exception: RequestValidationError
    ) -> JSONResponse:
        return _error_response(400, data=_validation_data(exception))

    @application.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exception: StarletteHTTPException
    ) -> JSONResponse:
        status = exception.status_code
        return _error_response(status, headers=exception.headers)

    @application.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exception: IntegrityError) -> JSONResponse:
        return _error_response(409)

    @application.exception_handler(OperationalError)
    async def operational_error_handler(
        request: Request, exception: OperationalError
    ) -> JSONResponse:
        if _is_sqlite_full(exception):
            return _error_response(507)
        if _is_sqlite_busy(exception):
            return _error_response(503)
        logger.error("数据库操作失败；返回安全通用错误")
        return _error_response(500)
