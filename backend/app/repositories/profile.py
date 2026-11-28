"""本人档案、当前门店和历史门店关系的只读数据库查询。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Province, Store, UserProfile, UserStore


def profile_for_user(session: Session, user_id: int) -> UserProfile | None:
    return session.scalar(select(UserProfile).where(UserProfile.user_id == user_id))


def current_store_for_user(session: Session, user_id: int) -> tuple[Store, str] | None:
    # 先取最新一条关系（包括null解绑标记），不能先过滤空店而复活历史绑定。
    latest_store_id = (
        select(UserStore.store_id)
        .where(UserStore.user_id == user_id)
        .order_by(UserStore.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    statement = (
        select(Store, Province.province_name)
        .join(Province, Province.province_id == Store.province_id)
        .where(Store.store_id == latest_store_id)
    )
    row = session.execute(statement).one_or_none()
    return None if row is None else (row[0], row[1])


def store_relations_for_user(
    session: Session, user_id: int, *, page: int, size: int
) -> tuple[list[UserStore], int]:
    if page < 1 or not 1 <= size <= 200:
        raise ValueError("invalid pagination values")
    total = (
        session.scalar(
            select(func.count()).select_from(UserStore).where(UserStore.user_id == user_id)
        )
        or 0
    )
    offset = (page - 1) * size
    if offset >= total:
        return [], total
    statement = (
        select(UserStore)
        .where(UserStore.user_id == user_id)
        .order_by(UserStore.id.desc())
        .offset(offset)
        .limit(size)
    )
    return list(session.scalars(statement)), total
