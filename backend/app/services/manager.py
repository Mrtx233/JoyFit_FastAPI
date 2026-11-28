"""店长本店读取与独立写锁后的角色/权限/归属复验。"""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AuthenticatedUser, authenticate_user
from app.core.transactions import transaction
from app.models import Store as StoreModel
from app.models import User, UserProfile
from app.models.base import utc_now
from app.repositories import manager as repository
from app.repositories.authorization import latest_user_store
from app.repositories.profile import profile_for_user
from app.schemas.common import Page
from app.schemas.manager import (
    Membership,
    MembershipUpdate,
    StorePatch,
    StorePerson,
    StoreUserCounts,
    StoreUsersQuery,
)
from app.schemas.profile import Store
from app.services.content_images import validate_content_image_binding
from app.services.profile import read_store as read_personal_store


def managed_store_id(session: Session, principal: AuthenticatedUser, permission: str) -> int:
    if principal.role_id != 2 or permission not in principal.permissions:
        raise ApiError(403)
    relation = latest_user_store(session, principal.user_id)
    if relation is None or relation.store_id is None:
        raise ApiError(403)
    return relation.store_id


def read_store(session: Session, principal: AuthenticatedUser) -> Store:
    managed_store_id(session, principal, "manager:select")
    result = read_personal_store(session, principal.user_id)
    if result is None:
        raise ApiError(403)
    return result


def read_users(
    session: Session, principal: AuthenticatedUser, params: StoreUsersQuery
) -> Page[StorePerson]:
    store_id = managed_store_id(session, principal, "manager:select")
    rows, total = repository.store_people(session, store_id, params)
    return Page[StorePerson].from_records(
        [StorePerson.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_user_counts(
    session: Session, principal: AuthenticatedUser, status: str
) -> StoreUserCounts:
    store_id = managed_store_id(session, principal, "manager:select")
    counts = repository.store_people_counts(session, store_id, status)
    members, coaches = counts.get(3, 0), counts.get(4, 0)
    return StoreUserCounts(total=members + coaches, members=members, coaches=coaches)


def update_store(session: Session, token: str, settings: Settings, payload: StorePatch) -> Store:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        store_id = managed_store_id(session, principal, "manager:store:update")
        store = session.get(StoreModel, store_id)
        if store is None:
            raise ApiError(403)
        changes = payload.model_dump(exclude_unset=True)
        if "store_image_url" in changes:
            validate_content_image_binding(
                session, principal.user_id, store.store_image_url, payload.store_image_url, settings
            )
        for name, value in changes.items():
            setattr(store, name, value)
        session.flush()
        result = read_personal_store(session, principal.user_id)
        assert result is not None
    return result


def update_membership(
    session: Session, token: str, settings: Settings, user_id: int, payload: MembershipUpdate
) -> Membership:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        store_id = managed_store_id(session, principal, "manager:membership:update")
        member = session.get(User, user_id)
        if member is None:
            raise ApiError(404)
        relation = latest_user_store(session, user_id)
        if member.role_id != 3 or relation is None or relation.store_id != store_id:
            raise ApiError(403)
        profile = profile_for_user(session, user_id)
        if profile is None:
            profile = UserProfile(user_id=user_id, create_time=utc_now())
            session.add(profile)
        profile.join_time = payload.join_time
        profile.expire_date = payload.expire_date
        session.flush()
        result = Membership.model_validate(
            {"userId": user_id, "joinTime": profile.join_time, "expireDate": profile.expire_date}
        )
    return result
