"""管理员账号/档案/门店变更：锁内重验、整批最终状态保护与持久会话失效。"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import bcrypt
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AuthenticatedUser, authenticate_user
from app.core.transactions import transaction
from app.models import Store, User, UserProfile, UserStore
from app.models.base import utc_now
from app.repositories import admin_users as repository
from app.repositories.authorization import latest_user_store
from app.repositories.profile import profile_for_user
from app.schemas.admin_users import (
    AdminUser,
    AdminUserBatch,
    AdminUserCreate,
    AdminUserPatch,
    AssignStore,
    BatchUpdated,
    CountsQuery,
    ResourceCounts,
    RoleCount,
    RoleCounts,
    Statistics,
    StoreAssigned,
    UsersQuery,
)
from app.schemas.auth import SafeUser
from app.schemas.common import Page
from app.schemas.manager import MembershipUpdate
from app.schemas.profile import Store as StoreOutput
from app.services.auth import password_bytes
from app.services.profile import profile_output
from app.services.schedule_guards import ensure_no_future_coach_schedules
from app.services.uploads import validate_avatar_binding


def admin_access(principal: AuthenticatedUser, permission: str) -> None:
    if principal.role_id != 1 or permission not in principal.permissions:
        raise ApiError(403)


def output(details: repository.UserDetails) -> AdminUser:
    user, profile, store, province_name = details
    store_data = None
    if store is not None:
        values = {
            field.alias or name: province_name if name == "province_name" else getattr(store, name)
            for name, field in StoreOutput.model_fields.items()
        }
        store_data = StoreOutput.model_validate(values)
    return AdminUser.model_validate(
        {
            "user": SafeUser.model_validate(user, from_attributes=True, by_name=True),
            "profile": profile_output(profile),
            "currentStore": store_data,
        }
    )


def read_user(session: Session, principal: AuthenticatedUser, user_id: int) -> AdminUser:
    admin_access(principal, "admin:select")
    return output_for_id(session, user_id)


def output_for_id(session: Session, user_id: int) -> AdminUser:
    details = repository.user_details(session, [user_id])
    if user_id not in details:
        raise ApiError(404)
    return output(details[user_id])


def read_users(
    session: Session, principal: AuthenticatedUser, params: UsersQuery
) -> Page[AdminUser]:
    admin_access(principal, "admin:select")
    rows, total = repository.list_users(session, params)
    return Page[AdminUser].from_records(
        [output(row) for row in rows], total=total, page=params.page, size=params.size
    )


def read_counts(session: Session, principal: AuthenticatedUser, params: CountsQuery) -> RoleCounts:
    admin_access(principal, "admin:select")
    counts = repository.role_counts(session, params.store_id, params.status)
    return RoleCounts(
        total=sum(counts.values()),
        records=[
            RoleCount.model_validate({"roleId": role_id, "count": counts.get(role_id, 0)})
            for role_id in range(1, 5)
        ],
    )


def read_statistics(session: Session, principal: AuthenticatedUser) -> Statistics:
    counts = read_counts(session, principal, CountsQuery())
    return Statistics.model_validate(
        {
            "userTotal": counts.total,
            "roleCounts": counts.records,
            "resourceCounts": ResourceCounts.model_validate(repository.resource_counts(session)),
        }
    )


def _unique_final_values(
    session: Session, users: dict[int, User], changes: dict[int, dict[str, Any]]
) -> None:
    keys = [
        changes[user_id].get("username", user.username).casefold()
        for user_id, user in users.items()
    ]
    phones = [changes[user_id].get("phone", user.phone) for user_id, user in users.items()]
    nonnull_phones = [phone for phone in phones if phone is not None]
    if len(set(keys)) != len(keys) or len(set(nonnull_phones)) != len(nonnull_phones):
        raise ApiError(409)
    duplicate = session.scalar(
        select(User.user_id)
        .where(
            User.user_id.not_in(users),
            or_(User.username_key.in_(keys), User.phone.in_(nonnull_phones)),
        )
        .limit(1)
    )
    if duplicate is not None:
        raise ApiError(409)


def create_user(
    session: Session, token: str, settings: Settings, payload: AdminUserCreate
) -> AdminUser:
    hashed = bcrypt.hashpw(password_bytes(payload.user.password), bcrypt.gensalt(rounds=12)).decode(
        "ascii"
    )
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        admin_access(principal, "admin:users:create")
        fields = payload.user.model_dump(exclude={"password"})
        conditions = [User.username_key == payload.user.username.casefold()]
        if payload.user.phone is not None:
            conditions.append(User.phone == payload.user.phone)
        duplicate = session.scalar(select(User.user_id).where(or_(*conditions)).limit(1))
        if duplicate is not None:
            raise ApiError(409)
        user = User(**fields, password=hashed, auth_version=1)
        session.add(user)
        session.flush()
        profile = UserProfile(user_id=user.user_id, create_time=utc_now())
        if "avatar_url" in payload.profile.model_fields_set:
            validate_avatar_binding(
                session, user.user_id, None, payload.profile.avatar_url, settings
            )
        for name, value in payload.profile.model_dump(exclude_unset=True).items():
            setattr(profile, name, value)
        session.add(profile)
        session.flush()
        result = output_for_id(session, user.user_id)
    return result


def _apply_patches(
    session: Session,
    principal: AuthenticatedUser,
    settings: Settings,
    items: list[tuple[int, AdminUserPatch]],
) -> list[AdminUser]:
    ids = [user_id for user_id, _ in items]
    users = {
        user.user_id: user for user in session.scalars(select(User).where(User.user_id.in_(ids)))
    }
    if len(users) != len(ids):
        raise ApiError(404)
    changes = {
        user_id: {} if patch.user is None else patch.user.model_dump(exclude_unset=True)
        for user_id, patch in items
    }
    _unique_final_values(session, users, changes)
    old_admins = (
        session.scalar(
            select(func.count()).select_from(User).where(User.role_id == 1, User.status == 1)
        )
        or 0
    )
    final_admins = old_admins
    profiles: dict[int, UserProfile | None] = {}
    for user_id, patch in items:
        user = users[user_id]
        fields = changes[user_id]
        role_id, status = fields.get("role_id", user.role_id), fields.get("status", user.status)
        if user.status == 1 and status == 0:
            admin_access(principal, "admin:users:deactivate")
            if user_id == principal.user_id:
                raise ApiError(409)
        final_admins += int(role_id == 1 and status == 1) - int(
            user.role_id == 1 and user.status == 1
        )
        if user.role_id == 4 and (role_id != 4 or (user.status == 1 and status == 0)):
            ensure_no_future_coach_schedules(session, user_id)
        profile = profile_for_user(session, user_id)
        profiles[user_id] = profile
        if patch.profile is not None:
            values = patch.profile.model_dump(exclude_unset=True)
            join_time = values.get("join_time", None if profile is None else profile.join_time)
            expire_date = values.get(
                "expire_date", None if profile is None else profile.expire_date
            )
            try:
                MembershipUpdate.model_validate({"joinTime": join_time, "expireDate": expire_date})
            except ValidationError:
                raise ApiError(400) from None
            if "avatar_url" in values:
                validate_avatar_binding(
                    session, user_id, profile, patch.profile.avatar_url, settings
                )
    if final_admins < 1:
        raise ApiError(409)
    # 临时释放本批发生变化的唯一键，允许合法交换；整段仍在同一IMMEDIATE事务内。
    for user_id, user in users.items():
        fields = changes[user_id]
        if "username" in fields and fields["username"].casefold() != user.username_key:
            user.username = f"__joyfit_batch_{uuid4().hex}"
        if "phone" in fields and fields["phone"] != user.phone:
            user.phone = None
    session.flush()
    for user_id, patch in items:
        user = users[user_id]
        fields = changes[user_id]
        old_role = user.role_id
        # 保存临时释放前的display变化由提交字段与原查询快照单独判定。
        sensitive_change = any(
            name in fields and fields[name] != getattr(user, name)
            for name in ("username", "role_id", "status")
        )
        for name, value in fields.items():
            setattr(user, name, value)
        if sensitive_change:
            user.auth_version += 1
        if (old_role == 1) != (user.role_id == 1):
            session.add(UserStore(user_id=user_id, role_id=user.role_id, store_id=None))
        if patch.profile is not None:
            profile = profiles[user_id]
            if profile is None:
                profile = UserProfile(user_id=user_id, create_time=utc_now())
                session.add(profile)
            for name, value in patch.profile.model_dump(exclude_unset=True).items():
                setattr(profile, name, value)
    session.flush()
    details = repository.user_details(session, ids)
    return [output(details[user_id]) for user_id in ids]


def patch_user(
    session: Session, token: str, settings: Settings, user_id: int, payload: AdminUserPatch
) -> AdminUser:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        admin_access(principal, "admin:users:update")
        result = _apply_patches(session, principal, settings, [(user_id, payload)])[0]
    return result


def batch_users(
    session: Session, token: str, settings: Settings, payload: AdminUserBatch
) -> BatchUpdated:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        admin_access(principal, "admin:users:update")
        records = _apply_patches(
            session, principal, settings, [(item.user_id, item) for item in payload.items]
        )
        result = BatchUpdated.model_validate({"updatedCount": len(records), "records": records})
    return result


def deactivate_user(session: Session, token: str, settings: Settings, user_id: int) -> None:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        admin_access(principal, "admin:users:deactivate")
        user = session.get(User, user_id)
        if user is None:
            raise ApiError(404)
        if user_id == principal.user_id:
            raise ApiError(409)
        if user.status == 0:
            return
        patch = AdminUserPatch.model_validate({"user": {"status": 0}})
        _apply_patches(session, principal, settings, [(user_id, patch)])


def assign_store(
    session: Session, token: str, settings: Settings, user_id: int, payload: AssignStore
) -> StoreAssigned:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        admin_access(principal, "admin:users:assign-store")
        user = session.get(User, user_id)
        if user is None or session.get(Store, payload.store_id) is None:
            raise ApiError(404)
        if user.role_id == 1:
            raise ApiError(400)
        previous = latest_user_store(session, user_id)
        if previous is not None and previous.store_id == payload.store_id:
            row = previous
        else:
            if user.role_id == 4:
                ensure_no_future_coach_schedules(session, user_id)
            row = UserStore(user_id=user_id, role_id=user.role_id, store_id=payload.store_id)
            session.add(row)
            session.flush()
        result = StoreAssigned.model_validate(
            {"userId": user_id, "storeId": payload.store_id, "relationId": row.id}
        )
    return result
