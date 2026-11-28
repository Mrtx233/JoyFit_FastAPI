"""公开论坛读取；帖子可见性和其子列表在同一请求Session快照内核对。"""

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.repositories.public_forum import (
    post_is_visible,
    public_comments,
    public_likes,
    public_posts,
    visible_post,
)
from app.schemas.common import Page, PageParams
from app.schemas.public_forum import Comment, PostDetail, PostLike, PostSummary


def read_posts(session: Session, params: PageParams) -> Page[PostSummary]:
    rows, total = public_posts(session, params)
    return Page[PostSummary].from_records(
        [PostSummary.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_post(session: Session, post_id: int) -> PostDetail:
    row = visible_post(session, post_id)
    if row is None:
        raise ApiError(404)
    return PostDetail.model_validate(row, by_name=True)


def read_comments(session: Session, post_id: int, params: PageParams) -> Page[Comment]:
    if not post_is_visible(session, post_id):
        raise ApiError(404)
    rows, total = public_comments(session, post_id, params)
    return Page[Comment].from_records(
        [Comment.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_likes(session: Session, post_id: int, params: PageParams) -> Page[PostLike]:
    if not post_is_visible(session, post_id):
        raise ApiError(404)
    rows, total = public_likes(session, post_id, params)
    return Page[PostLike].from_records(
        [PostLike.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )
