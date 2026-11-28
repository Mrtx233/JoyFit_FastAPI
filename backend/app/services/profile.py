"""本人资料及凭据写事务；在串行写锁内重验会话与精确字段权限。"""

from __future__ import annotations

from pathlib import Path

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AccessRule, authenticate_user, check_access
from app.core.transactions import transaction
from app.models import User, UserProfile
from app.models.base import utc_now
from app.repositories.profile import (
    current_store_for_user,
    profile_for_user,
    store_relations_for_user,
)
from app.schemas.auth import SafeUser
from app.schemas.common import Page, PageParams
from app.schemas.profile import (
    PasswordChange,
    PasswordChanged,
    Profile,
    ProfilePatch,
    ReauthProfile,
    Store,
    StoreRelation,
)
from app.services.auth import password_bytes, verify_password

_PROFILE_FIELDS = frozenset({"gender", "birthday", "height_cm", "weight_kg", "avatar_url", "intro"})


def profile_write_rule(payload: ProfilePatch) -> AccessRule:
    return (
        AccessRule.SELF_WRITE if payload.model_fields_set == {"phone"} else AccessRule.PROFILE_WRITE
    )


def profile_output(profile: UserProfile | None) -> Profile | None:
    return (
        None
        if profile is None
        else Profile.model_validate(profile, from_attributes=True, by_name=True)
    )


def read_profile(session: Session, user_id: int) -> Profile | None:
    return profile_output(profile_for_user(session, user_id))


def read_store(session: Session, user_id: int) -> Store | None:
    current = current_store_for_user(session, user_id)
    if current is None:
        return None
    store, province_name = current
    values = {
        field.alias or name: province_name if name == "province_name" else getattr(store, name)
        for name, field in Store.model_fields.items()
    }
    return Store.model_validate(values)


def read_store_relations(session: Session, user_id: int, params: PageParams) -> Page[StoreRelation]:
    records, total = store_relations_for_user(session, user_id, page=params.page, size=params.size)
    return Page[StoreRelation].from_records(
        [StoreRelation.model_validate(row, from_attributes=True, by_name=True) for row in records],
        total=total,
        page=params.page,
        size=params.size,
    )


def _validate_avatar_binding(
    profile: UserProfile | None, value: str | None, avatar_dir: Path
) -> None:
    if value is None:
        return
    # 当前持久资料只证明本账号既有绑定；公开可读文件不证明可新绑定。
    # 步骤09的上传服务将提供持久上传归属记录，再扩展新绑定验证。
    if profile is None or profile.avatar_url != value:
        raise ApiError(403)
    filename = value.removeprefix("/uploads/avatar/")
    root = avatar_dir.resolve()
    candidate = avatar_dir / filename
    if (
        root != avatar_dir.absolute()
        or candidate.is_symlink()
        or candidate.resolve().parent != root
        or not candidate.is_file()
    ):
        raise ApiError(404)


def update_profile(
    session: Session, token: str, settings: Settings, payload: ProfilePatch
) -> ReauthProfile:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        check_access(principal, profile_write_rule(payload))
        user = session.get(User, principal.user_id)
        assert user is not None
        profile = profile_for_user(session, user.user_id)
        changes = payload.model_dump(exclude_unset=True)

        if "avatar_url" in changes:
            _validate_avatar_binding(profile, payload.avatar_url, settings.avatar_dir)
        username_changed = "username" in changes and payload.username != user.username
        if "username" in changes:
            assert payload.username is not None
            duplicate = session.scalar(
                select(User.user_id).where(
                    User.username_key == payload.username.casefold(), User.user_id != user.user_id
                )
            )
            if duplicate is not None:
                raise ApiError(409)
            user.username = payload.username
        if "phone" in changes and payload.phone is not None:
            duplicate = session.scalar(
                select(User.user_id).where(
                    User.phone == payload.phone, User.user_id != user.user_id
                )
            )
            if duplicate is not None:
                raise ApiError(409)

        for name in {"phone", "real_name"} & changes.keys():
            setattr(user, name, changes[name])
        if _PROFILE_FIELDS & changes.keys():
            if profile is None:
                profile = UserProfile(user_id=user.user_id, create_time=utc_now())
                session.add(profile)
            for name in _PROFILE_FIELDS & changes.keys():
                setattr(profile, name, changes[name])
        if username_changed:
            user.auth_version += 1
        session.flush()
        result = ReauthProfile.model_validate(
            {
                "user": SafeUser.model_validate(user, from_attributes=True, by_name=True),
                "profile": profile_output(profile),
                "reauthRequired": username_changed,
            }
        )
    return result


def change_password(
    session: Session, token: str, settings: Settings, payload: PasswordChange
) -> PasswordChanged:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        check_access(principal, AccessRule.SELF_WRITE)
        user = session.get(User, principal.user_id)
        assert user is not None
        if not verify_password(password_bytes(payload.old_password), user.password):
            raise ApiError(400)
        user.password = bcrypt.hashpw(
            password_bytes(payload.new_password), bcrypt.gensalt(rounds=12)
        ).decode("ascii")
        user.auth_version += 1
        session.flush()
    return PasswordChanged.model_validate({"reauthRequired": True})
