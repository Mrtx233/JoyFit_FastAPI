"""管理员安全账号、档案原子批改、停用、转店和真实统计。"""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.forum import reject_body, reject_duplicate_query
from app.core.config import Settings
from app.core.security import AuthenticatedUser, bearer_token, require_permission, require_role
from app.db.session import get_session, get_write_session
from app.schemas.admin_users import (
    AdminUser,
    AdminUserBatch,
    AdminUserCreate,
    AdminUserPatch,
    AssignStore,
    BatchUpdated,
    CountsQuery,
    RoleCounts,
    Statistics,
    StoreAssigned,
    UsersQuery,
)
from app.schemas.common import Envelope, ErrorEnvelope, Page
from app.schemas.public_content import NoQuery, PositiveId
from app.services import admin_users as service

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-users"],
    dependencies=[Depends(require_role(1)), Depends(reject_duplicate_query)],
    responses={401: {"model": ErrorEnvelope}, 403: {"model": ErrorEnvelope}},
)
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
Reader = Annotated[AuthenticatedUser, Depends(require_permission("admin:select"))]
Creator = Annotated[AuthenticatedUser, Depends(require_permission("admin:users:create"))]
Updater = Annotated[AuthenticatedUser, Depends(require_permission("admin:users:update"))]
Deactivator = Annotated[AuthenticatedUser, Depends(require_permission("admin:users:deactivate"))]
Assigner = Annotated[AuthenticatedUser, Depends(require_permission("admin:users:assign-store"))]
EmptyQuery = Annotated[NoQuery, Query()]
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"},
}


def _credentials(request: Request) -> tuple[str, Settings]:
    return bearer_token(request.headers.get("Authorization")), cast(
        Settings, request.app.state.settings
    )


@router.get("/users", response_model=Envelope[Page[AdminUser]], dependencies=[Depends(reject_body)])
def get_users(
    user: Reader, session: ReadSession, params: Annotated[UsersQuery, Query()]
) -> Envelope[Page[AdminUser]]:
    return Envelope(code=200, message="操作成功", data=service.read_users(session, user, params))


@router.get(
    "/users/role-counts", response_model=Envelope[RoleCounts], dependencies=[Depends(reject_body)]
)
def get_role_counts(
    user: Reader, session: ReadSession, params: Annotated[CountsQuery, Query()]
) -> Envelope[RoleCounts]:
    return Envelope(code=200, message="操作成功", data=service.read_counts(session, user, params))


@router.patch("/users/batch", response_model=Envelope[BatchUpdated], responses=WRITE_ERRORS)
def patch_batch(
    request: Request,
    user: Updater,
    session: WriteSession,
    params: EmptyQuery,
    payload: AdminUserBatch,
) -> Envelope[BatchUpdated]:
    token, settings = _credentials(request)
    return Envelope(
        code=200, message="操作成功", data=service.batch_users(session, token, settings, payload)
    )


@router.post("/users", response_model=Envelope[AdminUser], responses=WRITE_ERRORS)
def post_user(
    request: Request,
    user: Creator,
    session: WriteSession,
    params: EmptyQuery,
    payload: AdminUserCreate,
) -> Envelope[AdminUser]:
    token, settings = _credentials(request)
    return Envelope(
        code=200, message="操作成功", data=service.create_user(session, token, settings, payload)
    )


@router.get(
    "/users/{userId}",
    response_model=Envelope[AdminUser],
    responses={404: {"model": ErrorEnvelope}},
    dependencies=[Depends(reject_body)],
)
def get_user(
    user: Reader,
    session: ReadSession,
    user_id: Annotated[PositiveId, Path(alias="userId")],
    params: EmptyQuery,
) -> Envelope[AdminUser]:
    return Envelope(code=200, message="操作成功", data=service.read_user(session, user, user_id))


@router.patch("/users/{userId}", response_model=Envelope[AdminUser], responses=WRITE_ERRORS)
def patch_user(
    request: Request,
    user: Updater,
    session: WriteSession,
    user_id: Annotated[PositiveId, Path(alias="userId")],
    params: EmptyQuery,
    payload: AdminUserPatch,
) -> Envelope[AdminUser]:
    token, settings = _credentials(request)
    return Envelope(
        code=200,
        message="操作成功",
        data=service.patch_user(session, token, settings, user_id, payload),
    )


@router.delete(
    "/users/{userId}",
    response_model=Envelope[None],
    responses=WRITE_ERRORS,
    dependencies=[Depends(reject_body)],
)
def delete_user(
    request: Request,
    user: Deactivator,
    session: WriteSession,
    user_id: Annotated[PositiveId, Path(alias="userId")],
    params: EmptyQuery,
) -> Envelope[None]:
    token, settings = _credentials(request)
    service.deactivate_user(session, token, settings, user_id)
    return Envelope(code=200, message="操作成功", data=None)


@router.put("/users/{userId}/store", response_model=Envelope[StoreAssigned], responses=WRITE_ERRORS)
def put_user_store(
    request: Request,
    user: Assigner,
    session: WriteSession,
    user_id: Annotated[PositiveId, Path(alias="userId")],
    params: EmptyQuery,
    payload: AssignStore,
) -> Envelope[StoreAssigned]:
    token, settings = _credentials(request)
    return Envelope(
        code=200,
        message="操作成功",
        data=service.assign_store(session, token, settings, user_id, payload),
    )


@router.get("/statistics", response_model=Envelope[Statistics], dependencies=[Depends(reject_body)])
def get_statistics(user: Reader, session: ReadSession, params: EmptyQuery) -> Envelope[Statistics]:
    return Envelope(code=200, message="操作成功", data=service.read_statistics(session, user))
