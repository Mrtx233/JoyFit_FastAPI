"""公共主数据的明确读取字段及有界查询参数。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, field_serializer, field_validator

from app.schemas.common import ApiModel, PageParams
from app.schemas.profile import Store as Store

MAX_DATABASE_ID = 2**63 - 1


def decimal_integer(value: Any) -> Any:
    # HTTP路径/query必须是ASCII十进制整数，不接受1.0、布尔、空白或科学计数。
    if isinstance(value, bool) or (
        isinstance(value, str) and (not value.isascii() or not value.isdecimal())
    ):
        raise ValueError("必须为十进制整数")
    if not isinstance(value, int | str):
        raise ValueError("必须为十进制整数")
    return value


PositiveId = Annotated[int, BeforeValidator(decimal_integer), Field(ge=1, le=MAX_DATABASE_ID)]
Difficulty = Annotated[int, BeforeValidator(decimal_integer), Field(ge=1, le=3)]
StoreType = Annotated[int, BeforeValidator(decimal_integer), Field(ge=1, le=2)]


class NoQuery(ApiModel):
    """字典和详情不接受未声明query。"""


class PublicPageParams(PageParams):
    @field_validator("page", "size", mode="before")
    @classmethod
    def integer_query(cls, value: Any) -> Any:
        return decimal_integer(value)


class StoreQuery(PublicPageParams):
    province_id: PositiveId | None = Field(default=None, alias="provinceId")
    store_type: StoreType | None = Field(default=None, alias="storeType")


class ActionQuery(PublicPageParams):
    category_id: PositiveId | None = Field(default=None, alias="categoryId")
    action_difficulty: Difficulty | None = Field(default=None, alias="actionDifficulty")
    keyword: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("keyword", mode="before")
    @classmethod
    def trim_keyword(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if "\x00" in value:
                raise ValueError("关键字不能含空字符")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("关键字必须为有效UTF-8") from None
        return value


class CourseQuery(PublicPageParams):
    category_id: PositiveId | None = Field(default=None, alias="categoryId")
    course_difficulty: Difficulty | None = Field(default=None, alias="courseDifficulty")


class Slogan(ApiModel):
    slogan_id: int = Field(alias="sloganId")
    slogan_name: str = Field(alias="sloganName")
    slogan_content: str = Field(alias="sloganContent")
    slogan_image_url: str | None = Field(alias="sloganImageUrl")
    status: int


class Province(ApiModel):
    province_id: int = Field(alias="provinceId")
    province_name: str = Field(alias="provinceName")
    center_lng: Decimal | None = Field(alias="centerLng")
    center_lat: Decimal | None = Field(alias="centerLat")

    @field_serializer("center_lng", "center_lat")
    def coordinate_number(self, value: Decimal | None) -> float | None:
        return None if value is None else float(value)


class ActionCategory(ApiModel):
    category_id: int = Field(alias="categoryId")
    category_name: str = Field(alias="categoryName")
    category_image_url: str | None = Field(alias="categoryImageUrl")


class Action(ApiModel):
    action_id: int = Field(alias="actionId")
    action_name: str = Field(alias="actionName")
    category_id: int = Field(alias="categoryId")
    action_difficulty: int | None = Field(alias="actionDifficulty")
    action_image_url: str | None = Field(alias="actionImageUrl")
    action_steps: str | None = Field(alias="actionSteps")
    attention_points: str | None = Field(alias="attentionPoints")
    applicable_equipment: str | None = Field(alias="applicableEquipment")
    applicable_store_type: int | None = Field(alias="applicableStoreType")


class CourseCategory(ApiModel):
    category_id: int = Field(alias="categoryId")
    category_name: str = Field(alias="categoryName")
    category_url: str | None = Field(alias="categoryUrl")
    description: str | None
    status: int


class Course(ApiModel):
    course_id: int = Field(alias="courseId")
    course_name: str = Field(alias="courseName")
    category_id: int = Field(alias="categoryId")
    course_difficulty: int | None = Field(alias="courseDifficulty")
    duration_minutes: int | None = Field(alias="durationMinutes")
    max_participants: int | None = Field(alias="maxParticipants")
    schedule_info: str | None = Field(alias="scheduleInfo")
    description: str | None
    status: int


class Activity(ApiModel):
    event_id: int = Field(alias="eventId")
    title: str
    event_date: date = Field(alias="eventDate")
    location: str
    status: str
    description: str
    tags: str | None
    prize: str | None
    scale: str | None
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
