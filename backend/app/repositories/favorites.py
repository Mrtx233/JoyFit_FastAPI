"""收藏按可信本人过滤；数据库分页、批量状态及唯一关系维护，不提交。"""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Action, ActionFavorite, Course, CourseCategory, CourseFavorite
from app.repositories.pagination import page_rows
from app.schemas.common import PageParams


def action_favorites(
    session: Session, user_id: int, params: PageParams
) -> tuple[list[tuple[ActionFavorite, Action]], int]:
    statement = (
        select(ActionFavorite, Action)
        .join(Action, Action.action_id == ActionFavorite.action_id)
        .where(ActionFavorite.user_id == user_id)
        .order_by(ActionFavorite.favorite_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [(row[0], row[1]) for row in rows], total


def course_favorites(
    session: Session, user_id: int, params: PageParams
) -> tuple[list[tuple[CourseFavorite, Course]], int]:
    # 历史收藏不随课程或分类停用消失，清理仍可走DELETE。
    statement = (
        select(CourseFavorite, Course)
        .join(Course, Course.course_id == CourseFavorite.course_id)
        .where(CourseFavorite.user_id == user_id)
        .order_by(CourseFavorite.favorite_id.desc())
    )
    rows, total = page_rows(session, statement, params)
    return [(row[0], row[1]) for row in rows], total


def favorited_action_ids(session: Session, user_id: int, ids: list[int]) -> set[int]:
    return set(
        session.scalars(
            select(ActionFavorite.action_id).where(
                ActionFavorite.user_id == user_id, ActionFavorite.action_id.in_(ids)
            )
        )
    )


def favorited_course_ids(session: Session, user_id: int, ids: list[int]) -> set[int]:
    return set(
        session.scalars(
            select(CourseFavorite.course_id).where(
                CourseFavorite.user_id == user_id, CourseFavorite.course_id.in_(ids)
            )
        )
    )


def action_exists(session: Session, action_id: int) -> bool:
    return session.scalar(select(Action.action_id).where(Action.action_id == action_id)) is not None


def course_status(session: Session, course_id: int) -> tuple[int, int] | None:
    row = session.execute(
        select(Course.status, CourseCategory.status)
        .join(CourseCategory, CourseCategory.category_id == Course.category_id)
        .where(Course.course_id == course_id)
    ).one_or_none()
    return None if row is None else (row[0], row[1])


def add_action_favorite(session: Session, user_id: int, action_id: int) -> None:
    existing = session.scalar(
        select(ActionFavorite.favorite_id).where(
            ActionFavorite.user_id == user_id, ActionFavorite.action_id == action_id
        )
    )
    if existing is None:
        session.add(ActionFavorite(user_id=user_id, action_id=action_id))


def add_course_favorite(session: Session, user_id: int, course_id: int) -> None:
    existing = session.scalar(
        select(CourseFavorite.favorite_id).where(
            CourseFavorite.user_id == user_id, CourseFavorite.course_id == course_id
        )
    )
    if existing is None:
        session.add(CourseFavorite(user_id=user_id, course_id=course_id))


def remove_action_favorite(session: Session, user_id: int, action_id: int) -> None:
    session.execute(
        delete(ActionFavorite).where(
            ActionFavorite.user_id == user_id, ActionFavorite.action_id == action_id
        )
    )


def remove_course_favorite(session: Session, user_id: int, course_id: int) -> None:
    session.execute(
        delete(CourseFavorite).where(
            CourseFavorite.user_id == user_id, CourseFavorite.course_id == course_id
        )
    )
