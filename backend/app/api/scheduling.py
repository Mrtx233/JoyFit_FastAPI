"""本店排期维护和会员/教练当前所属门店七天课表。"""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.forum import reject_body, reject_duplicate_query
from app.core.config import Settings
from app.core.security import (
    AccessRule,
    AuthenticatedUser,
    bearer_token,
    require_access,
    require_permission,
    require_role,
)
from app.db.session import get_session, get_write_session
from app.schemas.common import Envelope, ErrorEnvelope, Page
from app.schemas.public_content import NoQuery, PositiveId
from app.schemas.scheduling import (
    ManagerSchedulesQuery,
    MemberSchedulesQuery,
    Schedule,
    ScheduleCreate,
    SchedulePatch,
)
from app.services import scheduling as service

router = APIRouter(
    tags=["scheduling"],
    dependencies=[Depends(reject_duplicate_query)],
    responses={401: {"model": ErrorEnvelope}, 403: {"model": ErrorEnvelope}},
)
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
ManagerReader = Annotated[AuthenticatedUser, Depends(require_permission("manager:select"))]
ScheduleCreator = Annotated[
    AuthenticatedUser, Depends(require_permission("manager:schedule:create"))
]
ScheduleUpdater = Annotated[
    AuthenticatedUser, Depends(require_permission("manager:schedule:update"))
]
ScheduleDeleter = Annotated[
    AuthenticatedUser, Depends(require_permission("manager:schedule:delete"))
]
MemberReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.MEMBER_SCHEDULE))]
EmptyQuery = Annotated[NoQuery, Query()]
MANAGER_DEPENDENCIES = [Depends(require_role(2))]
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"},
}


@router.get(
    "/api/manager/store-course-schedules",
    response_model=Envelope[Page[Schedule]],
    dependencies=[*MANAGER_DEPENDENCIES, Depends(reject_body)],
)
def get_manager_schedules(
    user: ManagerReader, session: ReadSession, params: Annotated[ManagerSchedulesQuery, Query()]
) -> Envelope[Page[Schedule]]:
    return Envelope(
        code=200, message="操作成功", data=service.list_manager_schedules(session, user, params)
    )


@router.get(
    "/api/manager/store-course-schedules/{scheduleId}",
    response_model=Envelope[Schedule],
    responses={404: {"model": ErrorEnvelope}},
    dependencies=[*MANAGER_DEPENDENCIES, Depends(reject_body)],
)
def get_manager_schedule(
    user: ManagerReader,
    session: ReadSession,
    schedule_id: Annotated[PositiveId, Path(alias="scheduleId")],
    params: EmptyQuery,
) -> Envelope[Schedule]:
    return Envelope(
        code=200, message="操作成功", data=service.get_manager_schedule(session, user, schedule_id)
    )


@router.post(
    "/api/manager/store-course-schedules",
    response_model=Envelope[Schedule],
    responses=WRITE_ERRORS,
    dependencies=MANAGER_DEPENDENCIES,
)
def post_manager_schedule(
    request: Request,
    user: ScheduleCreator,
    session: WriteSession,
    params: EmptyQuery,
    payload: ScheduleCreate,
) -> Envelope[Schedule]:
    result = service.create_manager_schedule(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.patch(
    "/api/manager/store-course-schedules/{scheduleId}",
    response_model=Envelope[Schedule],
    responses=WRITE_ERRORS,
    dependencies=MANAGER_DEPENDENCIES,
)
def patch_manager_schedule(
    request: Request,
    user: ScheduleUpdater,
    session: WriteSession,
    schedule_id: Annotated[PositiveId, Path(alias="scheduleId")],
    params: EmptyQuery,
    payload: SchedulePatch,
) -> Envelope[Schedule]:
    result = service.patch_manager_schedule(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        schedule_id,
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.delete(
    "/api/manager/store-course-schedules/{scheduleId}",
    response_model=Envelope[None],
    responses={404: {"model": ErrorEnvelope}, 503: WRITE_ERRORS[503]},
    dependencies=[*MANAGER_DEPENDENCIES, Depends(reject_body)],
)
def delete_manager_schedule(
    request: Request,
    user: ScheduleDeleter,
    session: WriteSession,
    schedule_id: Annotated[PositiveId, Path(alias="scheduleId")],
    params: EmptyQuery,
) -> Envelope[None]:
    service.delete_manager_schedule(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        schedule_id,
    )
    return Envelope(code=200, message="操作成功", data=None)


@router.get(
    "/api/me/store-course-schedules",
    response_model=Envelope[Page[Schedule]],
    dependencies=[Depends(reject_body)],
)
def get_my_store_schedules(
    user: MemberReader, session: ReadSession, params: Annotated[MemberSchedulesQuery, Query()]
) -> Envelope[Page[Schedule]]:
    return Envelope(
        code=200, message="操作成功", data=service.list_my_store_schedules(session, user, params)
    )
