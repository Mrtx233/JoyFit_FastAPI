from fastapi import APIRouter, Request, Response

from app.db.health import database_is_ready
from app.schemas.health import Envelope, LiveStatus, ReadyStatus

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/live", response_model=Envelope[LiveStatus])
def live() -> Envelope[LiveStatus]:
    return Envelope(code=200, message="操作成功", data=LiveStatus())


@router.get(
    "/ready",
    response_model=Envelope[ReadyStatus],
    responses={503: {"model": Envelope[ReadyStatus], "description": "数据库或必要迁移未就绪"}},
)
def ready(request: Request, response: Response) -> Envelope[ReadyStatus]:
    if database_is_ready(request.app.state.engine, request.app.state.settings.database_path):
        return Envelope(code=200, message="操作成功", data=ReadyStatus(status="ready"))
    response.status_code = 503
    return Envelope(code=503, message="服务暂不可用", data=ReadyStatus(status="notReady"))
