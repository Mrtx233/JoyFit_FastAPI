"""每请求认证、精确权限和对象归属依赖。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.db.session import get_session
from app.models import TokenRevocation, User
from app.repositories.authorization import latest_user_store, permission_codes_for_role
from app.schemas.auth import SafeUser
from app.services.auth import decode_access_token, token_digest

SessionDependency = Annotated[Session, Depends(get_session)]
ROLE_IDS = frozenset({1, 2, 3, 4})


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    user: SafeUser
    auth_version: int
    permissions: frozenset[str]

    @property
    def user_id(self) -> int:
        return self.user.user_id

    @property
    def role_id(self) -> int:
        return self.user.role_id


class AccessRule(StrEnum):
    ME_PROFILE = "me_profile"
    PROFILE = "profile"
    LEGACY_READ = "legacy_read"
    MEMBER_SCHEDULE = "member_schedule"
    PROFILE_WRITE = "profile_write"
    SELF_WRITE = "self_write"


_PUBLIC_ROUTE_PATTERNS = frozenset(
    {
        ("POST", "/api/auth/register"),
        ("POST", "/api/auth/login"),
        ("GET", "/api/health/live"),
        ("GET", "/api/health/ready"),
        ("GET", "/api/index/slogans"),
        ("GET", "/api/index/provinces"),
        ("GET", "/api/index/stores"),
        ("GET", "/api/index/stores/{storeId}"),
        ("GET", "/api/index/action-categories"),
        ("GET", "/api/index/actions"),
        ("GET", "/api/index/actions/{actionId}"),
        ("GET", "/api/index/course-categories"),
        ("GET", "/api/index/courses"),
        ("GET", "/api/index/courses/{courseId}"),
        ("GET", "/api/index/forum/posts"),
        ("GET", "/api/index/forum/posts/{postId}"),
        ("GET", "/api/index/forum/posts/{postId}/comments"),
        ("GET", "/api/index/forum/posts/{postId}/likes"),
        ("GET", "/api/index/activities"),
        ("GET", "/api/index/activities/{eventId}"),
        ("GET", "/avatar/{imageId}"),
        ("HEAD", "/avatar/{imageId}"),
        ("GET", "/uploads/avatar/{imageId}"),
        ("HEAD", "/uploads/avatar/{imageId}"),
    }
)
_SELF_AUTHENTICATING_ROUTES = frozenset(
    {
        ("POST", "/api/auth/refresh"),
        ("POST", "/api/auth/logout"),
    }
)
_PUBLIC_DOCUMENTATION_ROUTES = frozenset(
    {
        ("GET", "/docs"),
        ("GET", "/docs/oauth2-redirect"),
        ("GET", "/redoc"),
        ("GET", "/openapi.json"),
    }
)


def bearer_token(value: str | None) -> str:
    if value is None or len(value) > 8300:
        raise ApiError(401)
    scheme, separator, token = value.partition(" ")
    if (
        not separator
        or scheme.casefold() != "bearer"
        or not token
        or token.strip() != token
        or any(character.isspace() for character in token)
        or not token.isascii()
    ):
        raise ApiError(401)
    return token


def is_public_route(method: str, route_path: str) -> bool:
    """只接受已匹配路由的声明模板，避免动态段公开同层新静态端点。"""
    return (method.upper(), route_path) in _PUBLIC_ROUTE_PATTERNS


def _principal_from_request(
    request: Request,
    authorization: str | None,
    session: Session,
    settings: Settings,
) -> AuthenticatedUser:
    cached = getattr(request.state, "authenticated_user", None)
    if isinstance(cached, AuthenticatedUser):
        return cached

    principal = authenticate_user(session, bearer_token(authorization), settings)
    request.state.authenticated_user = principal
    return principal


def authenticate_user(session: Session, token: str, settings: Settings) -> AuthenticatedUser:
    """从当前事务重建可信身份；写服务在取得写锁后调用，不复用请求缓存。"""
    claims = decode_access_token(token, settings)
    user = session.get(User, claims.user_id)
    if (
        user is None
        or user.status != 1
        or user.role_id not in ROLE_IDS
        or user.auth_version != claims.auth_version
        or session.get(TokenRevocation, token_digest(token)) is not None
    ):
        raise ApiError(401)

    principal = AuthenticatedUser(
        user=SafeUser.model_validate(
            {
                "userId": user.user_id,
                "roleId": user.role_id,
                "username": user.username,
                "realName": user.real_name,
                "phone": user.phone,
                "status": user.status,
            }
        ),
        auth_version=user.auth_version,
        permissions=permission_codes_for_role(session, user.role_id),
    )
    return principal


def check_access(user: AuthenticatedUser, rule: AccessRule) -> None:
    if not _allows_rule(user, rule):
        raise ApiError(403)


def get_current_user(
    request: Request,
    session: SessionDependency,
) -> AuthenticatedUser:
    settings: Settings = request.app.state.settings
    return _principal_from_request(request, request.headers.get("Authorization"), session, settings)


def default_auth_guard(
    request: Request,
    session: SessionDependency,
) -> None:
    path = getattr(request.scope.get("route"), "path", "")
    route_key = (request.method.upper(), path)
    if route_key in _PUBLIC_DOCUMENTATION_ROUTES:
        return
    if is_public_route(request.method, path):
        return
    if route_key in _SELF_AUTHENTICATING_ROUTES:
        return
    _principal_from_request(
        request, request.headers.get("Authorization"), session, request.app.state.settings
    )


def require_role(*allowed_role_ids: int) -> Callable[..., AuthenticatedUser]:
    allowed = frozenset(allowed_role_ids)
    if not allowed or not allowed.issubset(ROLE_IDS):
        raise ValueError("role requirements must use one or more fixed role IDs")

    def dependency(
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        if current_user.role_id not in allowed:
            raise ApiError(403)
        return current_user

    return dependency


def require_permission(permission_code: str) -> Callable[..., AuthenticatedUser]:
    if not permission_code or len(permission_code) > 64:
        raise ValueError("permission code must be a non-empty bounded string")

    def dependency(
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        if permission_code not in current_user.permissions:
            raise ApiError(403)
        return current_user

    return dependency


def _allows_rule(user: AuthenticatedUser, rule: AccessRule) -> bool:
    role_id = user.role_id
    permissions = user.permissions
    if rule is AccessRule.ME_PROFILE:
        return "profile:all" in permissions or (role_id == 1 and "admin:select" in permissions)
    if rule is AccessRule.PROFILE:
        return "profile:all" in permissions
    if rule is AccessRule.LEGACY_READ:
        return (
            "profile:all" in permissions
            or (role_id == 2 and "manager:select" in permissions)
            or (role_id in {3, 4} and "member:select" in permissions)
        )
    if rule is AccessRule.MEMBER_SCHEDULE:
        return role_id in {3, 4} and "member:select" in permissions
    if rule is AccessRule.PROFILE_WRITE:
        return "profile:update" in permissions
    if rule is AccessRule.SELF_WRITE:
        return (
            "profile:update" in permissions
            or (role_id == 2 and "manager:self:update" in permissions)
            or (role_id in {3, 4} and "member:self:update" in permissions)
        )
    return False


def require_access(rule: AccessRule) -> Callable[..., AuthenticatedUser]:
    def dependency(
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        check_access(current_user, rule)
        return current_user

    return dependency


def _path_id(request: Request, parameter_name: str) -> int:
    value = request.path_params.get(parameter_name)
    if (
        not isinstance(value, str)
        or len(value) > 19
        or not value.isascii()
        or not value.isdecimal()
    ):
        raise ApiError(400)
    parsed = int(value)
    if not 1 <= parsed <= 2**63 - 1:
        raise ApiError(400)
    return parsed


def require_self(path_parameter: str = "userId") -> Callable[..., AuthenticatedUser]:
    def dependency(
        request: Request,
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        if current_user.user_id != _path_id(request, path_parameter):
            raise ApiError(403)
        return current_user

    return dependency


def require_current_store(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: SessionDependency,
) -> int:
    relation = latest_user_store(session, current_user.user_id)
    if relation is None or relation.store_id is None:
        raise ApiError(403)
    return relation.store_id


def require_managed_member(path_parameter: str = "userId") -> Callable[..., int]:
    def dependency(
        request: Request,
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
        session: SessionDependency,
    ) -> int:
        if current_user.role_id != 2:
            raise ApiError(403)
        manager_relation = latest_user_store(session, current_user.user_id)
        if manager_relation is None or manager_relation.store_id is None:
            raise ApiError(403)

        member_id = _path_id(request, path_parameter)
        member = session.get(User, member_id)
        if member is None:
            raise ApiError(404)
        if member.role_id != 3:
            raise ApiError(403)

        member_relation = latest_user_store(session, member.user_id)
        if member_relation is None or member_relation.store_id != manager_relation.store_id:
            raise ApiError(403)
        return member.user_id

    return dependency
