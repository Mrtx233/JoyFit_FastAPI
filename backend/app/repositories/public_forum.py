"""公开论坛只读投影；数据库分页、稳定排序且不加载账号或档案实体。"""

from sqlalchemy import RowMapping, case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import Label

from app.models import ForumComment, ForumLike, ForumPost, User
from app.repositories.pagination import page_rows
from app.schemas.common import PageParams


def _nickname() -> Label[str]:
    return case(
        (func.length(func.trim(User.real_name)) > 0, User.real_name),
        else_=User.username,
    ).label("author_nickname")


def public_posts(session: Session, params: PageParams) -> tuple[list[RowMapping], int]:
    statement = (
        select(
            ForumPost.post_id,
            ForumPost.user_id,
            _nickname(),
            ForumPost.title,
            func.substr(ForumPost.content, 1, 200).label("excerpt"),
            ForumPost.like_count,
            ForumPost.comment_count,
            ForumPost.created_at,
            ForumPost.status,
        )
        .join(User, User.user_id == ForumPost.user_id)
        .where(ForumPost.status == 1)
        .order_by(ForumPost.created_at.desc(), ForumPost.post_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def visible_post(session: Session, post_id: int) -> RowMapping | None:
    statement = (
        select(
            ForumPost.post_id,
            ForumPost.user_id,
            _nickname(),
            ForumPost.title,
            ForumPost.content,
            ForumPost.like_count,
            ForumPost.comment_count,
            ForumPost.created_at,
            ForumPost.status,
        )
        .join(User, User.user_id == ForumPost.user_id)
        .where(ForumPost.post_id == post_id, ForumPost.status == 1)
    )
    row = session.execute(statement).one_or_none()
    return None if row is None else row._mapping


def post_is_visible(session: Session, post_id: int) -> bool:
    return (
        session.scalar(
            select(ForumPost.post_id).where(ForumPost.post_id == post_id, ForumPost.status == 1)
        )
        is not None
    )


def public_comments(
    session: Session, post_id: int, params: PageParams
) -> tuple[list[RowMapping], int]:
    statement = (
        select(
            ForumComment.comment_id,
            ForumComment.post_id,
            ForumComment.user_id,
            _nickname(),
            ForumComment.parent_id,
            ForumComment.content,
            ForumComment.created_at,
            ForumComment.status,
        )
        .join(User, User.user_id == ForumComment.user_id)
        .where(ForumComment.post_id == post_id, ForumComment.status == 1)
        .order_by(ForumComment.created_at.asc(), ForumComment.comment_id.asc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def public_likes(
    session: Session, post_id: int, params: PageParams
) -> tuple[list[RowMapping], int]:
    statement = (
        select(
            ForumLike.like_id,
            ForumLike.post_id,
            ForumLike.user_id,
            _nickname(),
            ForumLike.created_at,
        )
        .join(User, User.user_id == ForumLike.user_id)
        .where(ForumLike.post_id == post_id)
        .order_by(ForumLike.like_id.asc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total
