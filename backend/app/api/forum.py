"""论坛创建、幂等点赞及本人的分页历史；公开读取另在index路由。"""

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
from app.schemas.forum import (
    CommentCreate,
    LikeState,
    LikeStatuses,
    LikeStatusQuery,
    OwnLike,
    PostCreate,
)
from app.schemas.public_content import NoQuery, PositiveId, PublicPageParams
from app.schemas.public_forum import Comment, PostDetail
from app.services import forum as service


def reject_duplicate_query(request: Request) -> None:
    if any(len(request.query_params.getlist(key)) != 1 for key in request.query_params):
        raise ApiError(400)


async def reject_body(request: Request) -> None:
    async for chunk in request.stream():
        if chunk:
            raise ApiError(400)


router = APIRouter(
    tags=["forum"],
    dependencies=[Depends(reject_duplicate_query)],
    responses={401: {"model": ErrorEnvelope}, 403: {"model": ErrorEnvelope}},
)
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
HistoryReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.PROFILE))]
LikeReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.LEGACY_READ))]
PostWriter = Annotated[AuthenticatedUser, Depends(require_permission("profile:post:create"))]
CommentWriter = Annotated[AuthenticatedUser, Depends(require_permission("profile:comment:create"))]
LikeWriter = Annotated[AuthenticatedUser, Depends(require_permission("profile:like:write"))]
PageQuery = Annotated[PublicPageParams, Query()]
EmptyQuery = Annotated[NoQuery, Query()]
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"}
}
TARGET_ERRORS: dict[int | str, dict[str, Any]] = {
    **WRITE_ERRORS,
    404: {"model": ErrorEnvelope, "description": "目标不存在或不可见"},
    409: {"model": ErrorEnvelope, "description": "已有计数与实际关系不一致"},
}


@router.get(
    "/api/me/forum/posts",
    response_model=Envelope[Page[PostDetail]],
    dependencies=[Depends(reject_body)],
)
def get_own_posts(
    user: HistoryReader, session: ReadSession, params: PageQuery
) -> Envelope[Page[PostDetail]]:
    return Envelope(
        code=200, message="操作成功", data=service.read_posts(session, user.user_id, params)
    )


@router.get(
    "/api/me/forum/comments",
    response_model=Envelope[Page[Comment]],
    dependencies=[Depends(reject_body)],
)
def get_own_comments(
    user: HistoryReader, session: ReadSession, params: PageQuery
) -> Envelope[Page[Comment]]:
    return Envelope(
        code=200, message="操作成功", data=service.read_comments(session, user.user_id, params)
    )


@router.get(
    "/api/me/forum/likes",
    response_model=Envelope[Page[OwnLike]],
    dependencies=[Depends(reject_body)],
)
def get_own_likes(
    user: LikeReader, session: ReadSession, params: PageQuery
) -> Envelope[Page[OwnLike]]:
    return Envelope(
        code=200, message="操作成功", data=service.read_likes(session, user.user_id, params)
    )


@router.get(
    "/api/me/forum/like-status",
    response_model=Envelope[LikeStatuses],
    dependencies=[Depends(reject_body)],
)
def get_like_status(
    user: LikeReader, session: ReadSession, params: Annotated[LikeStatusQuery, Query()]
) -> Envelope[LikeStatuses]:
    return Envelope(
        code=200,
        message="操作成功",
        data=service.read_like_status(session, user.user_id, params.parsed_ids),
    )


@router.post("/api/forum/posts", response_model=Envelope[PostDetail], responses=WRITE_ERRORS)
def post_post(
    request: Request,
    user: PostWriter,
    session: WriteSession,
    params: EmptyQuery,
    payload: PostCreate,
) -> Envelope[PostDetail]:
    result = service.create_post(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.post(
    "/api/forum/posts/{postId}/comments", response_model=Envelope[Comment], responses=TARGET_ERRORS
)
def post_comment(
    request: Request,
    user: CommentWriter,
    session: WriteSession,
    post_id: Annotated[PositiveId, Path(alias="postId")],
    params: EmptyQuery,
    payload: CommentCreate,
) -> Envelope[Comment]:
    result = service.create_comment(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        post_id,
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.put(
    "/api/forum/posts/{postId}/like",
    response_model=Envelope[LikeState],
    responses=TARGET_ERRORS,
    dependencies=[Depends(reject_body)],
)
def put_like(
    request: Request,
    user: LikeWriter,
    session: WriteSession,
    post_id: Annotated[PositiveId, Path(alias="postId")],
    params: EmptyQuery,
) -> Envelope[LikeState]:
    result = service.set_like(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        post_id,
        True,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.delete(
    "/api/forum/posts/{postId}/like",
    response_model=Envelope[LikeState],
    responses=TARGET_ERRORS,
    dependencies=[Depends(reject_body)],
)
def delete_like(
    request: Request,
    user: LikeWriter,
    session: WriteSession,
    post_id: Annotated[PositiveId, Path(alias="postId")],
    params: EmptyQuery,
) -> Envelope[LikeState]:
    result = service.set_like(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        post_id,
        False,
    )
    return Envelope(code=200, message="操作成功", data=result)
