"""认证业务服务：BCrypt 凭据、HS256 会话和持久 Token 吊销。"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.transactions import transaction
from app.models import Permission, RolePermission, TokenRevocation, User
from app.schemas.auth import AuthSession, LoginRequest, RegisterRequest, SafeUser


JWT_ALGORITHM = "HS256"
_REQUIRED_CLAIMS = [
    "sub",
    "userId",
    "jti",
    "iat",
    "exp",
    "iss",
    "aud",
    "authVersion",
]


@dataclass(frozen=True, slots=True)
class TokenClaims:
    user_id: int
    token_id: str
    issued_at: datetime
    expires_at: datetime
    auth_version: int


@dataclass(frozen=True, slots=True)
class _SessionSnapshot:
    user: dict[str, Any]
    permissions: list[str]
    auth_version: int


def _secret(settings: Settings) -> str:
    return settings.jwt_secret.get_secret_value()


def password_bytes(password: str) -> bytes:
    try:
        value = password.encode("utf-8")
    except UnicodeEncodeError:
        raise ApiError(400) from None
    if len(value) > 72:
        raise ApiError(400)
    return value


def _burn_password_check(password: bytes) -> None:
    """账号不存在/停用时执行与 BCrypt 同量级的工作，减少账号枚举时差。"""
    bcrypt.hashpw(password, bcrypt.gensalt(rounds=12))


def _verify_password(password: bytes, encoded_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password, encoded_hash.encode("ascii"))
    except (UnicodeEncodeError, ValueError, TypeError):
        return False


def _safe_user_values(user: User) -> dict[str, Any]:
    return {
        "userId": user.user_id,
        "roleId": user.role_id,
        "username": user.username,
        "realName": user.real_name,
        "phone": user.phone,
        "status": user.status,
    }


def _safe_user(user: User) -> SafeUser:
    return SafeUser.model_validate(_safe_user_values(user))


def _permissions(session: Session, role_id: int) -> list[str]:
    statement = (
        select(Permission.permission_code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
        .order_by(Permission.permission_code.asc())
    )
    return list(session.scalars(statement))


def _snapshot(session: Session, user: User) -> _SessionSnapshot:
    return _SessionSnapshot(
        user=_safe_user_values(user),
        permissions=_permissions(session, user.role_id),
        auth_version=user.auth_version,
    )


def _issue_session(
    snapshot: _SessionSnapshot,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> AuthSession:
    issued_at = now or datetime.now(UTC)
    issued_at = issued_at.astimezone(UTC).replace(microsecond=0)
    expires_at = issued_at + timedelta(seconds=settings.jwt_ttl_seconds)
    user_id = int(snapshot.user["userId"])
    claims = {
        "sub": str(user_id),
        "userId": user_id,
        "jti": str(uuid.uuid4()),
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "authVersion": snapshot.auth_version,
    }
    token = jwt.encode(claims, _secret(settings), algorithm=JWT_ALGORITHM)
    return AuthSession.model_validate(
        {
            "token": token,
            "tokenType": "Bearer",
            "expiresAt": expires_at,
            "user": snapshot.user,
            "permissions": snapshot.permissions,
        }
    )


def decode_access_token(token: str, settings: Settings) -> TokenClaims:
    if not token or len(token) > 8192 or not token.isascii():
        raise ApiError(401)
    try:
        payload = jwt.decode(
            token,
            _secret(settings),
            algorithms=[JWT_ALGORITHM],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": _REQUIRED_CLAIMS},
        )
    except InvalidTokenError:
        raise ApiError(401) from None

    user_id = payload.get("userId")
    auth_version = payload.get("authVersion")
    issued_value = payload.get("iat")
    expires_value = payload.get("exp")
    token_id = payload.get("jti")
    subject = payload.get("sub")
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id < 1
        or subject != str(user_id)
        or isinstance(auth_version, bool)
        or not isinstance(auth_version, int)
        or auth_version < 1
        or isinstance(issued_value, bool)
        or not isinstance(issued_value, int)
        or isinstance(expires_value, bool)
        or not isinstance(expires_value, int)
        or expires_value <= issued_value
        or not isinstance(token_id, str)
        or len(token_id) != 36
    ):
        raise ApiError(401)
    try:
        parsed_id = uuid.UUID(token_id)
    except (ValueError, AttributeError):
        raise ApiError(401) from None
    if str(parsed_id) != token_id.lower():
        raise ApiError(401)
    return TokenClaims(
        user_id=user_id,
        token_id=token_id,
        issued_at=datetime.fromtimestamp(issued_value, UTC),
        expires_at=datetime.fromtimestamp(expires_value, UTC),
        auth_version=auth_version,
    )


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def register_user(session: Session, request: RegisterRequest) -> SafeUser:
    password = password_bytes(request.password)
    password_hash = bcrypt.hashpw(password, bcrypt.gensalt(rounds=12)).decode("ascii")
    username_key = request.username.casefold()
    with transaction(session, immediate=True):
        existing = session.scalar(select(User.user_id).where(User.username_key == username_key))
        if existing is not None:
            raise ApiError(409)
        phone_exists = session.scalar(select(User.user_id).where(User.phone == request.phone))
        if phone_exists is not None:
            raise ApiError(409)
        user = User(
            role_id=3,
            username=request.username,
            username_key=username_key,
            password=password_hash,
            real_name=request.real_name,
            phone=request.phone,
            status=1,
            auth_version=1,
        )
        session.add(user)
        session.flush()
        result = _safe_user(user)
    return result


def authenticate(session: Session, request: LoginRequest, settings: Settings) -> AuthSession:
    password = password_bytes(request.password)
    user = session.scalar(select(User).where(User.username_key == request.username.casefold()))
    if user is None:
        _burn_password_check(password)
        raise ApiError(401)
    if user.status != 1:
        _burn_password_check(password)
        raise ApiError(401)
    if not _verify_password(password, user.password):
        raise ApiError(401)
    return _issue_session(_snapshot(session, user), settings)


def _valid_user_and_permissions(
    session: Session, claims: TokenClaims, token: str
) -> tuple[User, list[str]]:
    user = session.get(User, claims.user_id)
    if user is None or user.status != 1 or user.auth_version != claims.auth_version:
        raise ApiError(401)
    if session.get(TokenRevocation, token_digest(token)) is not None:
        raise ApiError(401)
    return user, _permissions(session, user.role_id)


def refresh_session(
    session: Session, token: str, claims: TokenClaims, settings: Settings
) -> AuthSession:
    with transaction(session, immediate=True):
        user, permissions = _valid_user_and_permissions(session, claims, token)
        session.add(
            TokenRevocation(
                token_hash=token_digest(token),
                expires_at=claims.expires_at,
            )
        )
        session.flush()
        snapshot = _SessionSnapshot(
            user=_safe_user_values(user),
            permissions=permissions,
            auth_version=user.auth_version,
        )
    # The new token is signed only after the old token's digest committed.
    return _issue_session(snapshot, settings)


def logout_session(session: Session, token: str, claims: TokenClaims) -> None:
    with transaction(session, immediate=True):
        user = session.get(User, claims.user_id)
        if user is None or user.status != 1 or user.auth_version != claims.auth_version:
            raise ApiError(401)
        digest = token_digest(token)
        revoked = session.get(TokenRevocation, digest)
        if revoked is None:
            session.add(TokenRevocation(token_hash=digest, expires_at=claims.expires_at))
            session.flush()
