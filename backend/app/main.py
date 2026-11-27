"""应用工厂；不在模块导入时读取密钥或创建运行数据。"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.health import router as health_router
from app.core.config import Settings
from app.core.logging import configure_logging
from app.db.engine import create_sqlite_engine
from app.db.session import create_session_factory
from app.schemas.health import Envelope


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings if settings is not None else Settings()
    configure_logging(configuration.log_level)
    logger = logging.getLogger("joyfit.lifecycle")
    engine = create_sqlite_engine(configuration.database_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configuration.create_runtime_directories()
        logger.info("应用已启动；数据库就绪状态由健康探针核验，不自动执行迁移")
        try:
            yield
        finally:
            engine.dispose()
            logger.info("应用已停止")

    application = FastAPI(title="JoyFit API", version="0.1.0", lifespan=lifespan)
    application.state.settings = configuration
    application.state.engine = engine
    application.state.session_factory = create_session_factory(engine)
    application.include_router(health_router)

    # 仅为骨架已有 HTTP 错误提供契约 envelope；完整业务错误设施在步骤05实现。
    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exception: HTTPException) -> JSONResponse:
        messages = {404: "资源不存在", 405: "请求方法不支持"}
        return JSONResponse(
            status_code=exception.status_code,
            content=Envelope[None](
                code=exception.status_code,
                message=messages.get(exception.status_code, "请求失败"),
                data=None,
            ).model_dump(mode="json"),
            headers=exception.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exception: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content=Envelope[None](code=400, message="请求参数无效", data=None).model_dump(
                mode="json"
            ),
        )

    if configuration.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=configuration.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )
    return application
