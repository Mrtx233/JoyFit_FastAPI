"""八类管理员主数据的明确字段、严格标量和部分修改语义。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.schemas.common import ApiModel
from app.schemas.manager import coordinate_schema, image_url
from app.schemas.profile import _DATE_PATTERN, _nullable_text
from app.schemas.public_content import (
    Difficulty,
    PositiveId,
    PublicPageParams,
    StoreType,
    decimal_integer,
)

BodyId = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
BinaryStatus = Annotated[int, Field(strict=True, ge=0, le=1)]
BodyDifficulty = Annotated[int, Field(strict=True, ge=1, le=3)]
BodyStoreType = Annotated[int, Field(strict=True, ge=1, le=2)]
PositiveQuantity = Annotated[int, Field(strict=True, ge=1, le=10000)]
QueryStatus = Annotated[int, Field(ge=0, le=1)]


class ContentInput(ApiModel):
    @field_validator("*", mode="before")
    @classmethod
    def normalize_values(cls, value: Any, info: ValidationInfo) -> Any:
        field = info.field_name or ""
        if field == "event_date":
            if isinstance(value, date) and not isinstance(value, datetime):
                return value
            if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
                return value
            raise ValueError("活动日期必须使用YYYY-MM-DD日期格式")
        if field.endswith(("_lng", "_lat")):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int | float | Decimal)
            ):
                raise ValueError("坐标必须为数字")
            return value
        # 数字字段保留原类型，让strict约束拒绝字符串、bool和浮点数。
        if field in {
            "category_id",
            "province_id",
            "store_type",
            "is_operating",
            "action_difficulty",
            "course_difficulty",
            "applicable_store_type",
            "duration_minutes",
            "max_participants",
        } or (field == "status" and cls.__name__ not in {"ActivityCreate", "ActivityPatch"}):
            return value
        return _nullable_text(value)

    @field_validator("*", mode="after")
    @classmethod
    def safe_text(cls, value: Any, info: ValidationInfo) -> Any:
        if not isinstance(value, str):
            return value
        if len(value.encode("utf-8")) > 65535:
            raise ValueError("文本UTF-8长度不得超过65535字节")
        if info.field_name in {
            "slogan_image_url",
            "store_image_url",
            "category_image_url",
            "action_image_url",
            "category_url",
        }:
            return image_url(value)
        return value

    @model_validator(mode="after")
    def coordinate_pairs(self) -> Any:
        for lng, lat in (("center_lng", "center_lat"), ("store_lng", "store_lat")):
            if not hasattr(self, lng):
                continue
            submitted = self.model_fields_set & {lng, lat}
            if submitted and (
                len(submitted) != 2 or (getattr(self, lng) is None) != (getattr(self, lat) is None)
            ):
                raise ValueError("经纬度必须成对提交有效数字或同时清空")
        return self


def _omit_patch_defaults(schema: dict[str, Any]) -> None:
    # PATCH未传字段保持数据库原值；内部省略哨兵不是请求的业务默认值。
    for field_schema in schema.get("properties", {}).values():
        field_schema.pop("default", None)


class ContentPatch(ContentInput):
    model_config = ConfigDict(json_schema_extra=_omit_patch_defaults)

    @model_validator(mode="after")
    def require_changes(self) -> Any:
        if not self.model_fields_set:
            raise ValueError("至少需要提交一个允许修改的字段")
        return self


class SloganCreate(ContentInput):
    slogan_name: str = Field(alias="sloganName", min_length=1, max_length=64)
    slogan_content: str = Field(alias="sloganContent", min_length=1, max_length=255)
    slogan_image_url: str | None = Field(default=None, alias="sloganImageUrl", max_length=255)
    status: BinaryStatus = 1


class SloganPatch(ContentPatch):
    slogan_name: str = Field(default="", alias="sloganName", min_length=1, max_length=64)
    slogan_content: str = Field(default="", alias="sloganContent", min_length=1, max_length=255)
    slogan_image_url: str | None = Field(default=None, alias="sloganImageUrl", max_length=255)
    status: BinaryStatus = 1


class ActivityCreate(ContentInput):
    title: str = Field(min_length=1, max_length=255)
    event_date: date = Field(alias="eventDate")
    location: str = Field(min_length=1, max_length=255)
    status: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=1, max_length=20000)
    tags: str | None = Field(default=None, max_length=255)
    prize: str | None = Field(default=None, max_length=100)
    scale: str | None = Field(default=None, max_length=100)


class ActivityPatch(ContentPatch):
    title: str = Field(default="", min_length=1, max_length=255)
    event_date: date = Field(default=date(2000, 1, 1), alias="eventDate")
    location: str = Field(default="", min_length=1, max_length=255)
    status: str = Field(default="", min_length=1, max_length=32)
    description: str = Field(default="", min_length=1, max_length=20000)
    tags: str | None = Field(default=None, max_length=255)
    prize: str | None = Field(default=None, max_length=100)
    scale: str | None = Field(default=None, max_length=100)


class ProvinceCreate(ContentInput):
    province_name: str = Field(alias="provinceName", min_length=1, max_length=64)
    center_lng: Decimal | None = Field(
        default=None,
        alias="centerLng",
        ge=-180,
        le=180,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )
    center_lat: Decimal | None = Field(
        default=None,
        alias="centerLat",
        ge=-90,
        le=90,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )


class ProvincePatch(ContentPatch):
    province_name: str = Field(default="", alias="provinceName", min_length=1, max_length=64)
    center_lng: Decimal | None = Field(
        default=None,
        alias="centerLng",
        ge=-180,
        le=180,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )
    center_lat: Decimal | None = Field(
        default=None,
        alias="centerLat",
        ge=-90,
        le=90,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )


class StoreCreate(ContentInput):
    store_name: str = Field(alias="storeName", min_length=1, max_length=64)
    store_type: BodyStoreType = Field(alias="storeType")
    province_id: BodyId = Field(alias="provinceId")
    city: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    store_phone: str | None = Field(default=None, alias="storePhone", max_length=20)
    store_image_url: str | None = Field(default=None, alias="storeImageUrl", max_length=255)
    store_introduction: str | None = Field(
        default=None, alias="storeIntroduction", max_length=20000
    )
    business_hours: str | None = Field(default=None, alias="businessHours", max_length=64)
    is_operating: BinaryStatus = Field(default=1, alias="isOperating")
    store_lng: Decimal | None = Field(
        default=None,
        alias="storeLng",
        ge=-180,
        le=180,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )
    store_lat: Decimal | None = Field(
        default=None,
        alias="storeLat",
        ge=-90,
        le=90,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )


class StorePatch(ContentPatch):
    store_name: str = Field(default="", alias="storeName", min_length=1, max_length=64)
    store_type: BodyStoreType = Field(default=1, alias="storeType")
    province_id: BodyId = Field(default=1, alias="provinceId")
    city: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    store_phone: str | None = Field(default=None, alias="storePhone", max_length=20)
    store_image_url: str | None = Field(default=None, alias="storeImageUrl", max_length=255)
    store_introduction: str | None = Field(
        default=None, alias="storeIntroduction", max_length=20000
    )
    business_hours: str | None = Field(default=None, alias="businessHours", max_length=64)
    is_operating: BinaryStatus = Field(default=1, alias="isOperating")
    store_lng: Decimal | None = Field(
        default=None,
        alias="storeLng",
        ge=-180,
        le=180,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )
    store_lat: Decimal | None = Field(
        default=None,
        alias="storeLat",
        ge=-90,
        le=90,
        decimal_places=6,
        json_schema_extra=coordinate_schema,
    )


class ActionCategoryCreate(ContentInput):
    category_name: str = Field(alias="categoryName", min_length=1, max_length=64)
    category_image_url: str | None = Field(default=None, alias="categoryImageUrl", max_length=255)


class ActionCategoryPatch(ContentPatch):
    category_name: str = Field(default="", alias="categoryName", min_length=1, max_length=64)
    category_image_url: str | None = Field(default=None, alias="categoryImageUrl", max_length=255)


class ActionCreate(ContentInput):
    action_name: str = Field(alias="actionName", min_length=1, max_length=64)
    category_id: BodyId = Field(alias="categoryId")
    action_difficulty: BodyDifficulty | None = Field(default=None, alias="actionDifficulty")
    action_image_url: str | None = Field(default=None, alias="actionImageUrl", max_length=255)
    action_steps: str | None = Field(default=None, alias="actionSteps", max_length=20000)
    attention_points: str | None = Field(default=None, alias="attentionPoints", max_length=20000)
    applicable_equipment: str | None = Field(
        default=None, alias="applicableEquipment", max_length=255
    )
    applicable_store_type: BodyDifficulty | None = Field(default=None, alias="applicableStoreType")


class ActionPatch(ContentPatch):
    action_name: str = Field(default="", alias="actionName", min_length=1, max_length=64)
    category_id: BodyId = Field(default=1, alias="categoryId")
    action_difficulty: BodyDifficulty | None = Field(default=None, alias="actionDifficulty")
    action_image_url: str | None = Field(default=None, alias="actionImageUrl", max_length=255)
    action_steps: str | None = Field(default=None, alias="actionSteps", max_length=20000)
    attention_points: str | None = Field(default=None, alias="attentionPoints", max_length=20000)
    applicable_equipment: str | None = Field(
        default=None, alias="applicableEquipment", max_length=255
    )
    applicable_store_type: BodyDifficulty | None = Field(default=None, alias="applicableStoreType")


class CourseCategoryCreate(ContentInput):
    category_name: str = Field(alias="categoryName", min_length=1, max_length=64)
    category_url: str | None = Field(default=None, alias="categoryUrl", max_length=255)
    description: str | None = Field(default=None, max_length=500)
    status: BinaryStatus = 1


class CourseCategoryPatch(ContentPatch):
    category_name: str = Field(default="", alias="categoryName", min_length=1, max_length=64)
    category_url: str | None = Field(default=None, alias="categoryUrl", max_length=255)
    description: str | None = Field(default=None, max_length=500)
    status: BinaryStatus = 1


class CourseCreate(ContentInput):
    course_name: str = Field(alias="courseName", min_length=1, max_length=64)
    category_id: BodyId = Field(alias="categoryId")
    course_difficulty: BodyDifficulty | None = Field(default=None, alias="courseDifficulty")
    duration_minutes: PositiveQuantity | None = Field(default=None, alias="durationMinutes")
    max_participants: PositiveQuantity | None = Field(default=None, alias="maxParticipants")
    schedule_info: str | None = Field(default=None, alias="scheduleInfo", max_length=20000)
    description: str | None = Field(default=None, max_length=20000)
    status: BinaryStatus = 1


class CoursePatch(ContentPatch):
    course_name: str = Field(default="", alias="courseName", min_length=1, max_length=64)
    category_id: BodyId = Field(default=1, alias="categoryId")
    course_difficulty: BodyDifficulty | None = Field(default=None, alias="courseDifficulty")
    duration_minutes: PositiveQuantity | None = Field(default=None, alias="durationMinutes")
    max_participants: PositiveQuantity | None = Field(default=None, alias="maxParticipants")
    schedule_info: str | None = Field(default=None, alias="scheduleInfo", max_length=20000)
    description: str | None = Field(default=None, max_length=20000)
    status: BinaryStatus = 1


class StatusQuery(PublicPageParams):
    status: QueryStatus | None = None

    @field_validator("status", mode="before")
    @classmethod
    def integer_status(cls, value: Any) -> Any:
        return None if value is None else decimal_integer(value)


class SlogansQuery(StatusQuery):
    pass


class ActivitiesQuery(PublicPageParams):
    status: str | None = Field(default=None, min_length=1, max_length=32)

    @field_validator("status", mode="before")
    @classmethod
    def status_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            normalized = _nullable_text(value)
            if normalized is None:
                raise ValueError("活动状态不得为空白")
            return normalized
        return value


class ProvincesQuery(PublicPageParams):
    pass


class StoresQuery(PublicPageParams):
    province_id: PositiveId | None = Field(default=None, alias="provinceId")
    store_type: StoreType | None = Field(default=None, alias="storeType")
    is_operating: QueryStatus | None = Field(default=None, alias="isOperating")

    @field_validator("is_operating", mode="before")
    @classmethod
    def integer_operating(cls, value: Any) -> Any:
        return None if value is None else decimal_integer(value)


class ActionCategoriesQuery(PublicPageParams):
    pass


class ActionsQuery(PublicPageParams):
    category_id: PositiveId | None = Field(default=None, alias="categoryId")
    action_difficulty: Difficulty | None = Field(default=None, alias="actionDifficulty")


class CourseCategoriesQuery(StatusQuery):
    pass


class CoursesQuery(StatusQuery):
    category_id: PositiveId | None = Field(default=None, alias="categoryId")
    course_difficulty: Difficulty | None = Field(default=None, alias="courseDifficulty")
