"""店长本店人员、门店与会员期限；客户端不能决定本店ID。"""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.forum import reject_body, reject_duplicate_query
from app.core.config import Settings
from app.core.security import AuthenticatedUser, bearer_token, require_permission, require_role
from app.db.session import get_session, get_write_session
from app.schemas.common import Envelope, ErrorEnvelope, Page
from app.schemas.manager import (
    Membership,
    MembershipUpdate,
    StoreCountsQuery,
    StorePatch,
    StorePerson,
    StoreUserCounts,
    StoreUsersQuery,
)
from app.schemas.profile import Store
from app.schemas.public_content import NoQuery, PositiveId
from app.services import manager as service

router = APIRouter(
    prefix="/api/manager",
    tags=["manager"],
    dependencies=[Depends(require_role(2)), Depends(reject_duplicate_query)],
    responses={401: {"model": ErrorEnvelope}, 403: {"model": ErrorEnvelope}},
)
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
ManagerReader = Annotated[AuthenticatedUser, Depends(require_permission("manager:select"))]
StoreWriter = Annotated[AuthenticatedUser, Depends(require_permission("manager:store:update"))]
MembershipWriter = Annotated[
    AuthenticatedUser, Depends(require_permission("manager:membership:update"))
]
EmptyQuery = Annotated[NoQuery, Query()]
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"},
}


@router.get("/store", response_model=Envelope[Store], dependencies=[Depends(reject_body)])
def get_store(user: ManagerReader, session: ReadSession, params: EmptyQuery) -> Envelope[Store]:
    return Envelope(code=200, message="操作成功", data=service.read_store(session, user))


@router.patch(
    "/store",
    response_model=Envelope[Store],
    responses={**WRITE_ERRORS, 404: {"model": ErrorEnvelope, "description": "已授权本地图不存在"}},
)
def patch_store(
    request: Request,
    user: StoreWriter,
    session: WriteSession,
    params: EmptyQuery,
    payload: StorePatch,
) -> Envelope[Store]:
    result = service.update_store(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)


@router.get(
    "/store/users",
    response_model=Envelope[Page[StorePerson]],
    dependencies=[Depends(reject_body)],
)
def get_store_users(
    user: ManagerReader, session: ReadSession, params: Annotated[StoreUsersQuery, Query()]
) -> Envelope[Page[StorePerson]]:
    return Envelope(code=200, message="操作成功", data=service.read_users(session, user, params))


@router.get(
    "/store/user-counts",
    response_model=Envelope[StoreUserCounts],
    dependencies=[Depends(reject_body)],
)
def get_store_user_counts(
    user: ManagerReader, session: ReadSession, params: Annotated[StoreCountsQuery, Query()]
) -> Envelope[StoreUserCounts]:
    return Envelope(
        code=200, message="操作成功", data=service.read_user_counts(session, user, params.status)
    )


@router.put(
    "/members/{userId}/membership",
    response_model=Envelope[Membership],
    responses={**WRITE_ERRORS, 404: {"model": ErrorEnvelope}},
)
def put_membership(
    request: Request,
    user: MembershipWriter,
    session: WriteSession,
    user_id: Annotated[PositiveId, Path(alias="userId")],
    params: EmptyQuery,
    payload: MembershipUpdate,
) -> Envelope[Membership]:
    result = service.update_membership(
        session,
        bearer_token(request.headers.get("Authorization")),
        cast(Settings, request.app.state.settings),
        user_id,
        payload,
    )
    return Envelope(code=200, message="操作成功", data=result)
