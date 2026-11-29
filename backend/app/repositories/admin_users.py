"""管理员SQL分页、安全关联投影和与列表同口径的角色/资源计数。"""

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import (
    Action,
    ActionCategory,
    ActivityEvent,
    Course,
    CourseCategory,
    Province,
    Slogan,
    Store,
    User,
    UserProfile,
    UserStore,
)
from app.repositories.pagination import page_rows
from app.schemas.admin_users import UsersQuery

type UserDetails = tuple[User, UserProfile | None, Store | None, str | None]


def users_statement(store_id: int | None, status: str, role_id: int | None = None) -> Select[User]:
    statement = select(User)
    if store_id is not None:
        current_store = (
            select(UserStore.store_id)
            .where(UserStore.user_id == User.user_id)
            .order_by(UserStore.id.desc())
            .limit(1)
            .correlate(User)
            .scalar_subquery()
        )
        statement = statement.where(current_store == store_id)
    if status != "all":
        statement = statement.where(User.status == int(status))
    if role_id is not None:
        statement = statement.where(User.role_id == role_id)
    return statement


def user_details(session: Session, ids: list[int]) -> dict[int, UserDetails]:
    if not ids:
        return {}
    current_store = (
        select(UserStore.store_id)
        .where(UserStore.user_id == User.user_id)
        .order_by(UserStore.id.desc())
        .limit(1)
        .correlate(User)
        .scalar_subquery()
    )
    rows = session.execute(
        select(User, UserProfile, Store, Province.province_name)
        .outerjoin(UserProfile, UserProfile.user_id == User.user_id)
        .outerjoin(Store, Store.store_id == current_store)
        .outerjoin(Province, Province.province_id == Store.province_id)
        .where(User.user_id.in_(ids))
    )
    return {row[0].user_id: (row[0], row[1], row[2], row[3]) for row in rows}


def list_users(session: Session, params: UsersQuery) -> tuple[list[UserDetails], int]:
    statement = users_statement(params.store_id, params.status, params.role_id).order_by(
        User.user_id.asc()
    )
    rows, total = page_rows(session, statement, params)
    ids = [row[0].user_id for row in rows]
    details = user_details(session, ids)
    return [details[user_id] for user_id in ids], total


def role_counts(
    session: Session, store_id: int | None = None, status: str = "all"
) -> dict[int, int]:
    statement = users_statement(store_id, status).with_only_columns(User.role_id, func.count())
    return {row[0]: row[1] for row in session.execute(statement.group_by(User.role_id))}


def resource_counts(session: Session) -> dict[str, int]:
    return {
        name: session.scalar(select(func.count()).select_from(model)) or 0
        for name, model in (
            ("slogans", Slogan),
            ("activities", ActivityEvent),
            ("storeProvinces", Province),
            ("stores", Store),
            ("actionCategories", ActionCategory),
            ("actions", Action),
            ("courseCategories", CourseCategory),
            ("courses", Course),
        )
    }
