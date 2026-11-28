"""本人收藏的明确PUT/DELETE、分页及有界状态读取。"""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import (
    AccessRule,
    AuthenticatedUser,
    bearer_token,
    require_access,
    require_permission,
)
from app.db.session import get_session, get_write_session
from app.schemas.common import Envelope, ErrorEnvelope, Page
from app.schemas.favorites import (
    ActionFavoriteState,
    ActionFavoriteStates,
    CourseFavoriteState,
    CourseFavoriteStates,
    FavoriteAction,
    FavoriteCourse,
    FavoriteStatusQuery,
)
from app.schemas.public_content import NoQuery, PositiveId, PublicPageParams
from app.services import favorites as service


async def validate_request(request: Request) -> None:
    if any(len(request.query_params.getlist(key)) != 1 for key in request.query_params):
        raise ApiError(400)
    # 契约无body：首个非空块即拒绝，不缓存或解码任意大小的用户输入。
    async for chunk in request.stream():
        if chunk:
            raise ApiError(400)


router = APIRouter(
    prefix="/api/me",
    tags=["favorites"],
    dependencies=[Depends(validate_request)],
    responses={
        401: {"model": ErrorEnvelope, "description": "会话无效或未登录"},
        403: {"model": ErrorEnvelope, "description": "缺少本操作所需权限"},
    },
)
Reader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.LEGACY_READ))]
Writer = Annotated[AuthenticatedUser, Depends(require_permission("profile:favorite:write"))]
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
PageQuery = Annotated[PublicPageParams, Query()]
StatusQuery = Annotated[FavoriteStatusQuery, Query()]
EmptyQuery = Annotated[NoQuery, Query()]
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"}
}
ACTION_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    404: {"model": ErrorEnvelope, "description": "收藏目标不存在"},
}
COURSE_ERRORS: dict[int | str, dict[str, Any]] = {
    **ACTION_ERRORS,
    409: {"model": ErrorEnvelope, "description": "课程或所属分类已停用"},
}


@router.get("/action-favorites", response_model=Envelope[Page[FavoriteAction]])
def get_action_favorites(
    user: Reader, session: ReadSession, params: PageQuery
) -> Envelope[Page[FavoriteAction]]:
    return Envelope(
        code=200,
        message="操作成功",
        data=service.read_action_favorites(session, user.user_id, params),
    )


@router.get("/course-favorites", response_model=Envelope[Page[FavoriteCourse]])
def get_course_favorites(
    user: Reader, session: ReadSession, params: PageQuery
) -> Envelope[Page[FavoriteCourse]]:
    return Envelope(
        code=200,
        message="操作成功",
        data=service.read_course_favorites(session, user.user_id, params),
    )


@router.get("/action-favorites/status", response_model=Envelope[ActionFavoriteStates])
def get_action_status(
    user: Reader, session: ReadSession, params: StatusQuery
) -> Envelope[ActionFavoriteStates]:
    return Envelope(
        code=200,
        message="操作成功",
        data=service.read_action_status(session, user.user_id, params.parsed_ids),
    )


@router.get("/course-favorites/status", response_model=Envelope[CourseFavoriteStates])
def get_course_status(
    user: Reader, session: ReadSession, params: StatusQuery
) -> Envelope[CourseFavoriteStates]:
    return Envelope(
        code=200,
        message="操作成功",
        data=service.read_course_status(session, user.user_id, params.parsed_ids),
    )


@router.put(
    "/action-favorites/{actionId}",
    response_model=Envelope[ActionFavoriteState],
    responses=ACTION_ERRORS,
)
def put_action_favorite(
    request: Request,
    user: Writer,
    session: WriteSession,
    action_id: Annotated[PositiveId, Path(alias="actionId")],
    params: EmptyQuery,
) -> Envelope[ActionFavoriteState]:
    data = service.set_action_favorite(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        action_id,
        True,
    )
    return Envelope(code=200, message="操作成功", data=data)


@router.delete(
    "/action-favorites/{actionId}",
    response_model=Envelope[ActionFavoriteState],
    responses=WRITE_ERRORS,
)
def delete_action_favorite(
    request: Request,
    user: Writer,
    session: WriteSession,
    action_id: Annotated[PositiveId, Path(alias="actionId")],
    params: EmptyQuery,
) -> Envelope[ActionFavoriteState]:
    data = service.set_action_favorite(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        action_id,
        False,
    )
    return Envelope(code=200, message="操作成功", data=data)


@router.put(
    "/course-favorites/{courseId}",
    response_model=Envelope[CourseFavoriteState],
    responses=COURSE_ERRORS,
)
def put_course_favorite(
    request: Request,
    user: Writer,
    session: WriteSession,
    course_id: Annotated[PositiveId, Path(alias="courseId")],
    params: EmptyQuery,
) -> Envelope[CourseFavoriteState]:
    data = service.set_course_favorite(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        course_id,
        True,
    )
    return Envelope(code=200, message="操作成功", data=data)


@router.delete(
    "/course-favorites/{courseId}",
    response_model=Envelope[CourseFavoriteState],
    responses=WRITE_ERRORS,
)
def delete_course_favorite(
    request: Request,
    user: Writer,
    session: WriteSession,
    course_id: Annotated[PositiveId, Path(alias="courseId")],
    params: EmptyQuery,
) -> Envelope[CourseFavoriteState]:
    data = service.set_course_favorite(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        course_id,
        False,
    )
    return Envelope(code=200, message="操作成功", data=data)
