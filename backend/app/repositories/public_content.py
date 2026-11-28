"""主数据公共可见性、筛选及稳定SQL分页；不提交事务。"""

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Action,
    ActionCategory,
    ActivityEvent,
    Course,
    CourseCategory,
    Province,
    Slogan,
)
from app.models import Store as StoreModel
from app.repositories.pagination import page_rows
from app.schemas.public_content import ActionQuery, CourseQuery, PublicPageParams, StoreQuery


def public_slogans(session: Session, params: PublicPageParams) -> tuple[list[Slogan], int]:
    rows, total = page_rows(
        session, select(Slogan).where(Slogan.status == 1).order_by(Slogan.slogan_id), params
    )
    return [row[0] for row in rows], total


def public_provinces(session: Session) -> list[Province]:
    return list(session.scalars(select(Province).order_by(Province.province_id)))


def _stores() -> Select[StoreModel, str]:
    return select(StoreModel, Province.province_name).join(
        Province, Province.province_id == StoreModel.province_id
    )


def public_stores(session: Session, params: StoreQuery) -> tuple[list[tuple[StoreModel, str]], int]:
    statement = _stores()
    if params.province_id is not None:
        statement = statement.where(StoreModel.province_id == params.province_id)
    if params.store_type is not None:
        statement = statement.where(StoreModel.store_type == params.store_type)
    rows, total = page_rows(session, statement.order_by(StoreModel.store_id), params)
    return [(row[0], row[1]) for row in rows], total


def public_store(session: Session, store_id: int) -> tuple[StoreModel, str] | None:
    row = session.execute(_stores().where(StoreModel.store_id == store_id)).one_or_none()
    return None if row is None else (row[0], row[1])


def public_action_categories(session: Session) -> list[ActionCategory]:
    return list(session.scalars(select(ActionCategory).order_by(ActionCategory.category_id)))


def public_actions(session: Session, params: ActionQuery) -> tuple[list[Action], int]:
    statement = select(Action)
    if params.category_id is not None:
        statement = statement.where(Action.category_id == params.category_id)
    if params.action_difficulty is not None:
        statement = statement.where(Action.action_difficulty == params.action_difficulty)
    if params.keyword is not None:
        # SQLite默认LIKE按ASCII不区分大小写；autoescape把%、_和转义符视为字面。
        statement = statement.where(
            or_(
                Action.action_name.contains(params.keyword, autoescape=True),
                Action.applicable_equipment.contains(params.keyword, autoescape=True),
            )
        )
    rows, total = page_rows(session, statement.order_by(Action.action_id), params)
    return [row[0] for row in rows], total


def public_action(session: Session, action_id: int) -> Action | None:
    return session.scalar(select(Action).where(Action.action_id == action_id))


def public_course_categories(session: Session) -> list[CourseCategory]:
    return list(
        session.scalars(
            select(CourseCategory)
            .where(CourseCategory.status == 1)
            .order_by(CourseCategory.category_id)
        )
    )


def _courses() -> Select[Course]:
    return select(Course).join(CourseCategory).where(Course.status == 1, CourseCategory.status == 1)


def public_courses(session: Session, params: CourseQuery) -> tuple[list[Course], int]:
    statement = _courses()
    if params.category_id is not None:
        statement = statement.where(Course.category_id == params.category_id)
    if params.course_difficulty is not None:
        statement = statement.where(Course.course_difficulty == params.course_difficulty)
    rows, total = page_rows(session, statement.order_by(Course.course_id), params)
    return [row[0] for row in rows], total


def public_course(session: Session, course_id: int) -> Course | None:
    return session.scalar(_courses().where(Course.course_id == course_id))


def public_activities(
    session: Session, params: PublicPageParams
) -> tuple[list[ActivityEvent], int]:
    rows, total = page_rows(
        session,
        select(ActivityEvent).order_by(
            ActivityEvent.created_at.desc(), ActivityEvent.event_id.desc()
        ),
        params,
    )
    return [row[0] for row in rows], total


def public_activity(session: Session, event_id: int) -> ActivityEvent | None:
    return session.scalar(select(ActivityEvent).where(ActivityEvent.event_id == event_id))
