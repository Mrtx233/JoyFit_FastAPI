"""管理员主数据真实CRUD；独立写事务内复验授权、引用和排期保护。"""

from typing import Any, cast

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AuthenticatedUser, authenticate_user
from app.core.transactions import transaction
from app.models import Action, ActionCategory, Course, CourseCategory, Province
from app.models import Store as StoreModel
from app.repositories.admin_content import (
    ContentResource,
    list_rows,
    resource_spec,
    synchronize_province_name,
)
from app.schemas.common import ApiModel, Page, PageParams
from app.services.content_images import validate_content_image_binding
from app.services.schedule_guards import (
    ensure_no_future_category_schedules,
    protect_course_update,
)


def check_admin(principal: AuthenticatedUser, permission: str) -> None:
    if principal.role_id != 1 or permission not in principal.permissions:
        raise ApiError(403)


def content_output(session: Session, spec: ContentResource, row: Any) -> ApiModel:
    if spec.model is StoreModel:
        province = session.get(Province, row.province_id)
        assert province is not None
        values = {
            name: province.province_name if name == "province_name" else getattr(row, name)
            for name in spec.output_schema.model_fields
        }
        return spec.output_schema.model_validate(values, by_name=True)
    return spec.output_schema.model_validate(row, from_attributes=True, by_name=True)


def list_resources(
    session: Session, principal: AuthenticatedUser, resource: str, params: PageParams
) -> Page[ApiModel]:
    check_admin(principal, "admin:select")
    spec = resource_spec(resource)
    rows, total = list_rows(session, spec, params)
    page_type = cast(type[Page[ApiModel]], Page.__class_getitem__(spec.output_schema))
    return page_type.from_records(
        [content_output(session, spec, row) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_resource(
    session: Session, principal: AuthenticatedUser, resource: str, resource_id: int
) -> ApiModel:
    check_admin(principal, "admin:select")
    spec = resource_spec(resource)
    row = session.get(spec.model, resource_id)
    if row is None:
        raise ApiError(404)
    return content_output(session, spec, row)


def validate_association(session: Session, spec: ContentResource, changes: dict[str, Any]) -> None:
    association: type[Any] | None = None
    key = "category_id"
    if spec.model is StoreModel:
        association, key = Province, "province_id"
    elif spec.model is Action:
        association = ActionCategory
    elif spec.model is Course:
        association = CourseCategory
    if association is not None and key in changes:
        related = session.get(association, changes[key])
        if related is None:
            raise ApiError(404)
        if spec.model is StoreModel:
            changes["province_name"] = related.province_name


def create_resource(
    session: Session, token: str, settings: Settings, resource: str, payload: ApiModel
) -> ApiModel:
    spec = resource_spec(resource)
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        check_admin(principal, "admin:content:create")
        values = payload.model_dump()
        validate_association(session, spec, values)
        for name in spec.image_fields:
            validate_content_image_binding(session, principal.user_id, None, values[name], settings)
        row = spec.model(**values)
        session.add(row)
        session.flush()
        result = content_output(session, spec, row)
    return result


def update_resource(
    session: Session,
    token: str,
    settings: Settings,
    resource: str,
    resource_id: int,
    payload: ApiModel,
) -> ApiModel:
    spec = resource_spec(resource)
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        check_admin(principal, "admin:content:update")
        row = session.get(spec.model, resource_id)
        if row is None:
            raise ApiError(404)
        changes = payload.model_dump(exclude_unset=True)
        validate_association(session, spec, changes)
        for name in spec.image_fields:
            if name in changes:
                validate_content_image_binding(
                    session, principal.user_id, getattr(row, name), changes[name], settings
                )
        if isinstance(row, Course):
            protect_course_update(session, row, changes)
        elif isinstance(row, CourseCategory) and changes.get("status") == 0:
            ensure_no_future_category_schedules(session, row.category_id)
        for name, value in changes.items():
            setattr(row, name, value)
        if isinstance(row, Province) and "province_name" in changes:
            synchronize_province_name(session, row)
        session.flush()
        result = content_output(session, spec, row)
    return result


def delete_resource(
    session: Session, token: str, settings: Settings, resource: str, resource_id: int
) -> None:
    spec = resource_spec(resource)
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        check_admin(principal, "admin:content:delete")
        row = session.get(spec.model, resource_id)
        if row is None:
            raise ApiError(404)
        session.delete(row)
        # RESTRICT外键在真实DELETE时生效，异常由统一安全处理器映射409。
        session.flush()
