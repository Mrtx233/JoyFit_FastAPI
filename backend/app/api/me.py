"""本人身份、资料、凭据和门店读取；对象身份只取可信会话。"""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    AccessRule,
    AuthenticatedUser,
    bearer_token,
    check_access,
    get_current_user,
    require_access,
)
from app.db.session import get_session, get_write_session
from app.schemas.common import Envelope, Page, PageParams
from app.schemas.profile import (
    PasswordChange,
    PasswordChanged,
    Profile,
    ProfilePatch,
    ReauthProfile,
    Store,
    StoreRelation,
)
from app.schemas.security import Me
from app.services.profile import (
    change_password,
    profile_write_rule,
    read_profile,
    read_store,
    read_store_relations,
    update_profile,
)

router = APIRouter(prefix="/api/me", tags=["me"])
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
ProfileReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.ME_PROFILE))]
StoreReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.LEGACY_READ))]
HistoryReader = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.PROFILE))]
SelfWriter = Annotated[AuthenticatedUser, Depends(require_access(AccessRule.SELF_WRITE))]


@router.get("", response_model=Envelope[Me])
def get_me(current_user: CurrentUser) -> Envelope[Me]:
    data = Me(user=current_user.user, permissions=sorted(current_user.permissions))
    return Envelope(code=200, message="操作成功", data=data)


@router.get("/profile", response_model=Envelope[Profile | None])
def get_profile(current_user: ProfileReader, session: ReadSession) -> Envelope[Profile | None]:
    return Envelope(code=200, message="操作成功", data=read_profile(session, current_user.user_id))


@router.patch("/profile", response_model=Envelope[ReauthProfile])
def patch_profile(
    request: Request, current_user: CurrentUser, session: WriteSession, payload: ProfilePatch
) -> Envelope[ReauthProfile]:
    check_access(current_user, profile_write_rule(payload))
    data = update_profile(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        payload,
    )
    return Envelope(code=200, message="操作成功", data=data)


@router.put("/password", response_model=Envelope[PasswordChanged])
def put_password(
    request: Request, current_user: SelfWriter, session: WriteSession, payload: PasswordChange
) -> Envelope[PasswordChanged]:
    data = change_password(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        payload,
    )
    return Envelope(code=200, message="操作成功", data=data)


@router.get("/store", response_model=Envelope[Store | None])
def get_store(current_user: StoreReader, session: ReadSession) -> Envelope[Store | None]:
    return Envelope(code=200, message="操作成功", data=read_store(session, current_user.user_id))


@router.get("/store-relations", response_model=Envelope[Page[StoreRelation]])
def get_store_relations(
    current_user: HistoryReader,
    session: ReadSession,
    params: Annotated[PageParams, Query()],
) -> Envelope[Page[StoreRelation]]:
    data = read_store_relations(session, current_user.user_id, params)
    return Envelope(code=200, message="操作成功", data=data)
