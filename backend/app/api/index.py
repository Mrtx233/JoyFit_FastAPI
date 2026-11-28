"""游客六大模块；只公开契约内GET，数据库工作在同步请求线程执行。"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.session import get_session
from app.schemas.common import Envelope, ErrorEnvelope, Page
from app.schemas.public_content import (
    Action,
    ActionCategory,
    ActionQuery,
    Activity,
    Course,
    CourseCategory,
    CourseQuery,
    NoQuery,
    PositiveId,
    Province,
    PublicPageParams,
    Slogan,
    Store,
    StoreQuery,
)
from app.schemas.public_forum import Comment, PostDetail, PostLike, PostSummary
from app.services import public_content as content
from app.services import public_forum as forum


def reject_duplicate_query(request: Request) -> None:
    keys = list(request.query_params.keys())
    if any(len(request.query_params.getlist(key)) != 1 for key in keys):
        raise ApiError(400)


router = APIRouter(
    prefix="/api/index", tags=["public"], dependencies=[Depends(reject_duplicate_query)]
)
ReadSession = Annotated[Session, Depends(get_session)]
PageQuery = Annotated[PublicPageParams, Query()]
EmptyQuery = Annotated[NoQuery, Query()]
NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorEnvelope, "description": "公开资源不存在或不可见"}
}


def _success[T](data: T) -> Envelope[T]:
    return Envelope(code=200, message="操作成功", data=data)


@router.get("/slogans", response_model=Envelope[Page[Slogan]])
def get_slogans(session: ReadSession, params: PageQuery) -> Envelope[Page[Slogan]]:
    return _success(content.read_slogans(session, params))


@router.get("/provinces", response_model=Envelope[list[Province]])
def get_provinces(session: ReadSession, params: EmptyQuery) -> Envelope[list[Province]]:
    return _success(content.read_provinces(session))


@router.get("/stores", response_model=Envelope[Page[Store]])
def get_stores(
    session: ReadSession, params: Annotated[StoreQuery, Query()]
) -> Envelope[Page[Store]]:
    return _success(content.read_stores(session, params))


@router.get("/stores/{storeId}", response_model=Envelope[Store], responses=NOT_FOUND)
def get_store(
    session: ReadSession, store_id: Annotated[PositiveId, Path(alias="storeId")], params: EmptyQuery
) -> Envelope[Store]:
    return _success(content.read_store(session, store_id))


@router.get("/action-categories", response_model=Envelope[list[ActionCategory]])
def get_action_categories(
    session: ReadSession, params: EmptyQuery
) -> Envelope[list[ActionCategory]]:
    return _success(content.read_action_categories(session))


@router.get("/actions", response_model=Envelope[Page[Action]])
def get_actions(
    session: ReadSession, params: Annotated[ActionQuery, Query()]
) -> Envelope[Page[Action]]:
    return _success(content.read_actions(session, params))


@router.get("/actions/{actionId}", response_model=Envelope[Action], responses=NOT_FOUND)
def get_action(
    session: ReadSession,
    action_id: Annotated[PositiveId, Path(alias="actionId")],
    params: EmptyQuery,
) -> Envelope[Action]:
    return _success(content.read_action(session, action_id))


@router.get("/course-categories", response_model=Envelope[list[CourseCategory]])
def get_course_categories(
    session: ReadSession, params: EmptyQuery
) -> Envelope[list[CourseCategory]]:
    return _success(content.read_course_categories(session))


@router.get("/courses", response_model=Envelope[Page[Course]])
def get_courses(
    session: ReadSession, params: Annotated[CourseQuery, Query()]
) -> Envelope[Page[Course]]:
    return _success(content.read_courses(session, params))


@router.get("/courses/{courseId}", response_model=Envelope[Course], responses=NOT_FOUND)
def get_course(
    session: ReadSession,
    course_id: Annotated[PositiveId, Path(alias="courseId")],
    params: EmptyQuery,
) -> Envelope[Course]:
    return _success(content.read_course(session, course_id))


@router.get("/activities", response_model=Envelope[Page[Activity]])
def get_activities(session: ReadSession, params: PageQuery) -> Envelope[Page[Activity]]:
    return _success(content.read_activities(session, params))


@router.get("/activities/{eventId}", response_model=Envelope[Activity], responses=NOT_FOUND)
def get_activity(
    session: ReadSession, event_id: Annotated[PositiveId, Path(alias="eventId")], params: EmptyQuery
) -> Envelope[Activity]:
    return _success(content.read_activity(session, event_id))


@router.get("/forum/posts", response_model=Envelope[Page[PostSummary]])
def get_posts(session: ReadSession, params: PageQuery) -> Envelope[Page[PostSummary]]:
    return _success(forum.read_posts(session, params))


@router.get("/forum/posts/{postId}", response_model=Envelope[PostDetail], responses=NOT_FOUND)
def get_post(
    session: ReadSession, post_id: Annotated[PositiveId, Path(alias="postId")], params: EmptyQuery
) -> Envelope[PostDetail]:
    return _success(forum.read_post(session, post_id))


@router.get(
    "/forum/posts/{postId}/comments", response_model=Envelope[Page[Comment]], responses=NOT_FOUND
)
def get_comments(
    session: ReadSession, post_id: Annotated[PositiveId, Path(alias="postId")], params: PageQuery
) -> Envelope[Page[Comment]]:
    return _success(forum.read_comments(session, post_id, params))


@router.get(
    "/forum/posts/{postId}/likes", response_model=Envelope[Page[PostLike]], responses=NOT_FOUND
)
def get_likes(
    session: ReadSession, post_id: Annotated[PositiveId, Path(alias="postId")], params: PageQuery
) -> Envelope[Page[PostLike]]:
    return _success(forum.read_likes(session, post_id, params))
