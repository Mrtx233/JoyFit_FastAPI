"""细粒度权限及最新门店关系查询。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Permission, RolePermission, UserStore


def permission_codes_for_role(session: Session, role_id: int) -> frozenset[str]:
    statement = (
        select(Permission.permission_code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
        .order_by(Permission.permission_code.asc())
    )
    return frozenset(session.scalars(statement))


def latest_user_store(session: Session, user_id: int) -> UserStore | None:
    statement = (
        select(UserStore).where(UserStore.user_id == user_id).order_by(UserStore.id.desc()).limit(1)
    )
    return session.scalar(statement)
