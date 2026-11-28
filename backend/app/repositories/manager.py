"""按最新门店关联选择当前人员，只投影本店业务白名单字段。"""

from sqlalchemy import RowMapping, Select, func, select
from sqlalchemy.orm import Session

from app.models import User, UserProfile, UserStore
from app.repositories.pagination import page_rows
from app.schemas.manager import StoreUsersQuery


def _current_people(store_id: int, status: str) -> Select[int, int]:
    latest = (
        select(UserStore.user_id, func.max(UserStore.id).label("latest_id"))
        .group_by(UserStore.user_id)
        .subquery()
    )
    statement = (
        select(User.user_id, User.role_id)
        .join(latest, latest.c.user_id == User.user_id)
        .join(UserStore, UserStore.id == latest.c.latest_id)
        .where(UserStore.store_id == store_id, User.role_id.in_((3, 4)))
    )
    if status != "all":
        statement = statement.where(User.status == int(status))
    return statement


def store_people(
    session: Session, store_id: int, params: StoreUsersQuery
) -> tuple[list[RowMapping], int]:
    current = _current_people(store_id, params.status).subquery()
    statement = (
        select(
            User.user_id,
            User.role_id,
            User.username,
            User.real_name,
            User.phone,
            User.status,
            UserProfile.level,
            UserProfile.avatar_url,
            UserProfile.join_time,
            UserProfile.expire_date,
        )
        .join(current, current.c.user_id == User.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.user_id)
        .order_by(User.user_id.asc())
    )
    if params.role_id is not None:
        statement = statement.where(User.role_id == params.role_id)
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def store_people_counts(session: Session, store_id: int, status: str) -> dict[int, int]:
    current = _current_people(store_id, status).subquery()
    statement = select(current.c.role_id, func.count()).group_by(current.c.role_id)
    return {role_id: count for role_id, count in session.execute(statement)}
