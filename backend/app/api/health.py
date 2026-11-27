from fastapi import APIRouter, Response

from app.schemas.health import Envelope, LiveStatus, ReadyStatus

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/live", response_model=Envelope[LiveStatus])
def live() -> Envelope[LiveStatus]:
    return Envelope(code=200, message="操作成功", data=LiveStatus())


@router.get(
    "/ready",
    response_model=Envelope[ReadyStatus],
    responses={503: {"model": Envelope[ReadyStatus], "description": "必要迁移尚未就绪"}},
)
def ready(response: Response) -> Envelope[ReadyStatus]:
    # 步骤02没有正式迁移，不能创建空库或 SELECT 1 后就宣称业务已就绪。
    # 步骤03须用正式迁移版本与真实数据库检查替换这个明确的阶段门槛。
    response.status_code = 503
    return Envelope(code=503, message="服务暂不可用", data=ReadyStatus(status="notReady"))
