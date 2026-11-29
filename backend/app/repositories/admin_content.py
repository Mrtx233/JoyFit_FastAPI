"""八类主数据的封闭资源登记、真实分页查询及省份冗余维护。"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (
    Action,
    ActionCategory,
    ActivityEvent,
    Course,
    CourseCategory,
    Province,
    Slogan,
)
from app.models import Store as StoreModel
from app.schemas import admin_content as inputs
from app.schemas import public_content as outputs
from app.schemas.common import ApiModel, PageParams


@dataclass(frozen=True)
class ContentResource:
    path: str
    model: type[Any]
    id_field: str
    id_alias: str
    output_schema: type[ApiModel]
    create_schema: type[ApiModel]
    patch_schema: type[ApiModel]
    query_schema: type[PageParams]
    descending: bool = False
    image_fields: tuple[str, ...] = ()


# 只有这八个已冻结资源可被路由工厂注册，没有任意表名/字段的客户端入口。
RESOURCES = {
    item.path: item
    for item in (
        ContentResource(
            "slogans",
            Slogan,
            "slogan_id",
            "sloganId",
            outputs.Slogan,
            inputs.SloganCreate,
            inputs.SloganPatch,
            inputs.SlogansQuery,
            descending=True,
            image_fields=("slogan_image_url",),
        ),
        ContentResource(
            "activities",
            ActivityEvent,
            "event_id",
            "eventId",
            outputs.Activity,
            inputs.ActivityCreate,
            inputs.ActivityPatch,
            inputs.ActivitiesQuery,
            descending=True,
        ),
        ContentResource(
            "store-provinces",
            Province,
            "province_id",
            "provinceId",
            outputs.Province,
            inputs.ProvinceCreate,
            inputs.ProvincePatch,
            inputs.ProvincesQuery,
        ),
        ContentResource(
            "stores",
            StoreModel,
            "store_id",
            "storeId",
            outputs.Store,
            inputs.StoreCreate,
            inputs.StorePatch,
            inputs.StoresQuery,
            image_fields=("store_image_url",),
        ),
        ContentResource(
            "action-categories",
            ActionCategory,
            "category_id",
            "categoryId",
            outputs.ActionCategory,
            inputs.ActionCategoryCreate,
            inputs.ActionCategoryPatch,
            inputs.ActionCategoriesQuery,
            image_fields=("category_image_url",),
        ),
        ContentResource(
            "actions",
            Action,
            "action_id",
            "actionId",
            outputs.Action,
            inputs.ActionCreate,
            inputs.ActionPatch,
            inputs.ActionsQuery,
            descending=True,
            image_fields=("action_image_url",),
        ),
        ContentResource(
            "course-categories",
            CourseCategory,
            "category_id",
            "categoryId",
            outputs.CourseCategory,
            inputs.CourseCategoryCreate,
            inputs.CourseCategoryPatch,
            inputs.CourseCategoriesQuery,
            image_fields=("category_url",),
        ),
        ContentResource(
            "courses",
            Course,
            "course_id",
            "courseId",
            outputs.Course,
            inputs.CourseCreate,
            inputs.CoursePatch,
            inputs.CoursesQuery,
            descending=True,
        ),
    )
}


def resource_spec(resource: str) -> ContentResource:
    try:
        return RESOURCES[resource]
    except KeyError:
        raise ValueError("未登记的管理员主数据资源") from None


def list_rows(session: Session, spec: ContentResource, params: PageParams) -> tuple[list[Any], int]:
    statement = select(spec.model)
    for name, value in params.model_dump().items():
        if name not in {"page", "size"} and value is not None:
            statement = statement.where(getattr(spec.model, name) == value)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    offset = (params.page - 1) * params.size
    if offset >= total:
        return [], total
    primary_key = getattr(spec.model, spec.id_field)
    if spec.model is ActivityEvent:
        statement = statement.order_by(ActivityEvent.created_at.desc(), primary_key.desc())
    else:
        statement = statement.order_by(primary_key.desc() if spec.descending else primary_key.asc())
    return list(session.scalars(statement.limit(params.size).offset(offset))), total


def synchronize_province_name(session: Session, province: Province) -> None:
    session.execute(
        update(StoreModel)
        .where(StoreModel.province_id == province.province_id)
        .values(province_name=province.province_name)
    )
