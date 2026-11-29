"""八类主数据40个明确登记操作；工厂保留各自真实OpenAPI字段。"""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.forum import reject_body, reject_duplicate_query
from app.core.config import Settings
from app.core.security import AuthenticatedUser, bearer_token, require_permission, require_role
from app.db.session import get_session, get_write_session
from app.repositories.admin_content import RESOURCES, ContentResource
from app.schemas.common import ApiModel, Envelope, ErrorEnvelope, Page
from app.schemas.public_content import NoQuery, PositiveId
from app.services import admin_content as service

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-content"],
    dependencies=[Depends(require_role(1)), Depends(reject_duplicate_query)],
    responses={401: {"model": ErrorEnvelope}, 403: {"model": ErrorEnvelope}},
)
ReadSession = Annotated[Session, Depends(get_session)]
WriteSession = Annotated[Session, Depends(get_write_session)]
Reader = Annotated[AuthenticatedUser, Depends(require_permission("admin:select"))]
Creator = Annotated[AuthenticatedUser, Depends(require_permission("admin:content:create"))]
Updater = Annotated[AuthenticatedUser, Depends(require_permission("admin:content:update"))]
Deleter = Annotated[AuthenticatedUser, Depends(require_permission("admin:content:delete"))]
EmptyQuery = Annotated[NoQuery, Query()]
TARGET_ERRORS: dict[int | str, dict[str, Any]] = {404: {"model": ErrorEnvelope}}
WRITE_ERRORS: dict[int | str, dict[str, Any]] = {
    **TARGET_ERRORS,
    409: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope, "description": "SQLite写锁有界等待耗尽"},
}


def register_resource(spec: ContentResource) -> None:
    def get_list(user: Reader, session: ReadSession, params: Any) -> Envelope[Any]:
        result = service.list_resources(session, user, spec.path, params)
        return Envelope(code=200, message="操作成功", data=result)

    def get_detail(
        user: Reader, session: ReadSession, resource_id: Any, params: EmptyQuery
    ) -> Envelope[Any]:
        result = service.read_resource(session, user, spec.path, resource_id)
        return Envelope(code=200, message="操作成功", data=result)

    def post_resource(
        request: Request, user: Creator, session: WriteSession, params: EmptyQuery, payload: Any
    ) -> Envelope[Any]:
        result = service.create_resource(
            session,
            bearer_token(request.headers.get("Authorization")),
            cast(Settings, request.app.state.settings),
            spec.path,
            payload,
        )
        return Envelope(code=200, message="操作成功", data=result)

    def patch_resource(
        request: Request,
        user: Updater,
        session: WriteSession,
        resource_id: Any,
        params: EmptyQuery,
        payload: Any,
    ) -> Envelope[Any]:
        result = service.update_resource(
            session,
            bearer_token(request.headers.get("Authorization")),
            cast(Settings, request.app.state.settings),
            spec.path,
            resource_id,
            payload,
        )
        return Envelope(code=200, message="操作成功", data=result)

    def delete_resource(
        request: Request, user: Deleter, session: WriteSession, resource_id: Any, params: EmptyQuery
    ) -> Envelope[None]:
        service.delete_resource(
            session,
            bearer_token(request.headers.get("Authorization")),
            cast(Settings, request.app.state.settings),
            spec.path,
            resource_id,
        )
        return Envelope(code=200, message="操作成功", data=None)

    # 函数注册前绑定实际Schema，FastAPI按真实类型生成body/query与读取模型。
    # 这些是服务端固定登记，不接收客户端资源类型或字段名。
    get_list.__annotations__["params"] = Annotated[spec.query_schema, Query()]
    post_resource.__annotations__["payload"] = spec.create_schema
    patch_resource.__annotations__["payload"] = spec.patch_schema
    for endpoint in (get_detail, patch_resource, delete_resource):
        endpoint.__annotations__["resource_id"] = Annotated[PositiveId, Path(alias=spec.id_alias)]
    path = f"/{spec.path}"
    detail_path = path + "/{" + spec.id_alias + "}"
    envelope = Envelope.__class_getitem__(spec.output_schema)
    page = cast(type[ApiModel], Page.__class_getitem__(spec.output_schema))
    common = {"name": spec.path.replace("-", "_")}
    router.add_api_route(
        path,
        get_list,
        methods=["GET"],
        response_model=Envelope.__class_getitem__(page),
        operation_id=f"admin_list_{common['name']}",
        dependencies=[Depends(reject_body)],
    )
    router.add_api_route(
        detail_path,
        get_detail,
        methods=["GET"],
        response_model=envelope,
        operation_id=f"admin_read_{common['name']}",
        responses=TARGET_ERRORS,
        dependencies=[Depends(reject_body)],
    )
    router.add_api_route(
        path,
        post_resource,
        methods=["POST"],
        response_model=envelope,
        operation_id=f"admin_create_{common['name']}",
        responses=WRITE_ERRORS,
    )
    router.add_api_route(
        detail_path,
        patch_resource,
        methods=["PATCH"],
        response_model=envelope,
        operation_id=f"admin_update_{common['name']}",
        responses=WRITE_ERRORS,
    )
    router.add_api_route(
        detail_path,
        delete_resource,
        methods=["DELETE"],
        response_model=Envelope[None],
        operation_id=f"admin_delete_{common['name']}",
        responses=WRITE_ERRORS,
        dependencies=[Depends(reject_body)],
    )


for _resource in RESOURCES.values():
    register_resource(_resource)
