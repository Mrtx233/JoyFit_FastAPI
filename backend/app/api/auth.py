"""游客认证入口。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.rate_limit import AuthRateLimiter
from app.db.session import get_session
from app.schemas.auth import AuthSession, LoginRequest, RegisterRequest, SafeUser
from app.schemas.common import Envelope
from app.services.auth import (
    authenticate,
    decode_access_token,
    logout_session,
    refresh_session,
    register_user,
)


router = APIRouter(prefix="/api/auth", tags=["auth"])
SessionDependency = Annotated[Session, Depends(get_session)]
AuthorizationHeader = Annotated[str | None, Header(alias="Authorization")]


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _rate_limit(request: Request, scope: str) -> None:
    settings = _settings(request)
    limiter: AuthRateLimiter = request.app.state.auth_rate_limiter
    address = request.client.host if request.client is not None else None
    key = limiter.client_key("auth", address)
    if scope == "login":
        limit = settings.auth_login_rate_limit
        window = settings.auth_login_rate_window_seconds
    else:
        limit = settings.auth_register_rate_limit
        window = settings.auth_register_rate_window_seconds
    retry_after = limiter.check(scope, key, limit=limit, window_seconds=window)
    if retry_after is not None:
        raise ApiError(429, headers={"Retry-After": str(retry_after)})


def _bearer_token(value: str | None) -> str:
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


@router.post("/register", response_model=Envelope[SafeUser])
def register(
    request: Request,
    payload: RegisterRequest,
    session: SessionDependency,
) -> Envelope[SafeUser]:
    _rate_limit(request, "register")
    user = register_user(session, payload)
    return Envelope(code=200, message="操作成功", data=user)


@router.post("/login", response_model=Envelope[AuthSession])
def login(
    request: Request,
    payload: LoginRequest,
    session: SessionDependency,
) -> Envelope[AuthSession]:
    _rate_limit(request, "login")
    result = authenticate(session, payload, _settings(request))
    return Envelope(code=200, message="操作成功", data=result)


@router.post("/refresh", response_model=Envelope[AuthSession])
def refresh(
    request: Request,
    session: SessionDependency,
    authorization: AuthorizationHeader = None,
) -> Envelope[AuthSession]:
    token = _bearer_token(authorization)
    settings = _settings(request)
    claims = decode_access_token(token, settings)
    result = refresh_session(session, token, claims, settings)
    return Envelope(code=200, message="操作成功", data=result)


@router.post("/logout", response_model=Envelope[None])
def logout(
    request: Request,
    session: SessionDependency,
    authorization: AuthorizationHeader = None,
) -> Envelope[None]:
    token = _bearer_token(authorization)
    claims = decode_access_token(token, _settings(request))
    logout_session(session, token, claims)
    return Envelope(code=200, message="操作成功", data=None)
