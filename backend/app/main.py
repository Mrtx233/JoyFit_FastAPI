"""应用工厂；不在模块导入时读取密钥或创建运行数据。"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin_content import router as admin_content_router
from app.api.admin_users import router as admin_users_router
from app.api.auth import router as auth_router
from app.api.favorites import router as favorites_router
from app.api.forum import router as forum_router
from app.api.health import router as health_router
from app.api.index import router as index_router
from app.api.manager import router as manager_router
from app.api.me import router as me_router
from app.api.scheduling import router as scheduling_router
from app.api.uploads import router as uploads_router
from app.core.config import Settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.core.openapi import install_api_openapi
from app.core.rate_limit import AuthRateLimiter
from app.core.security import default_auth_guard
from app.core.upload_body import UploadBodyLimitMiddleware
from app.db.engine import create_sqlite_engine
from app.db.session import create_session_factory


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

    application = FastAPI(
        title="JoyFit API",
        version="0.1.0",
        lifespan=lifespan,
        dependencies=[Depends(default_auth_guard)],
    )
    application.state.settings = configuration
    application.state.engine = engine
    application.state.session_factory = create_session_factory(engine)
    application.state.auth_rate_limiter = AuthRateLimiter()
    application.include_router(auth_router)
    application.include_router(me_router)
    application.include_router(favorites_router)
    application.include_router(forum_router)
    application.include_router(manager_router)
    application.include_router(scheduling_router)
    application.include_router(admin_users_router)
    application.include_router(admin_content_router)
    application.include_router(uploads_router)
    application.include_router(health_router)
    application.include_router(index_router)
    install_exception_handlers(application)
    install_api_openapi(application)
    application.add_middleware(UploadBodyLimitMiddleware)

    if configuration.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=configuration.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )
    return application
