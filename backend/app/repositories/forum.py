"""论坛本人读取和写事务查询；只投影公开昵称，不加载个人档案，不提交。"""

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


def own_posts(session: Session, user_id: int, params: PageParams) -> tuple[list[RowMapping], int]:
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
        .where(ForumPost.user_id == user_id)
        .order_by(ForumPost.post_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def own_comments(
    session: Session, user_id: int, params: PageParams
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
        .where(ForumComment.user_id == user_id)
        .order_by(ForumComment.comment_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def own_likes(session: Session, user_id: int, params: PageParams) -> tuple[list[RowMapping], int]:
    statement = (
        select(
            ForumLike.like_id,
            ForumLike.post_id,
            ForumLike.user_id,
            ForumLike.created_at,
            ForumPost.title.label("post_title"),
        )
        .join(ForumPost, ForumPost.post_id == ForumLike.post_id)
        .where(ForumLike.user_id == user_id)
        .order_by(ForumLike.like_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def visible_liked_ids(session: Session, user_id: int, ids: list[int]) -> set[int]:
    return set(
        session.scalars(
            select(ForumLike.post_id)
            .join(ForumPost, ForumPost.post_id == ForumLike.post_id)
            .where(ForumLike.user_id == user_id, ForumLike.post_id.in_(ids), ForumPost.status == 1)
        )
    )


def like_for_user(session: Session, post_id: int, user_id: int) -> ForumLike | None:
    return session.scalar(
        select(ForumLike).where(ForumLike.post_id == post_id, ForumLike.user_id == user_id)
    )


def actual_like_count(session: Session, post_id: int) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(ForumLike).where(ForumLike.post_id == post_id)
        )
        or 0
    )


def actual_comment_count(session: Session, post_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(ForumComment)
            .where(ForumComment.post_id == post_id, ForumComment.status == 1)
        )
        or 0
    )
