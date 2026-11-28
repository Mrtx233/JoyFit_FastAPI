"""本店人员/期限安全输出和店长白名单更新，保留未传与显式清空。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ApiModel
from app.schemas.profile import _DATE_PATTERN, _nullable_text
from app.schemas.public_content import PublicPageParams, decimal_integer


def image_url(value: str | None) -> str | None:
    """本地URL必须规范；显式外链只保存字符串，不由服务器抓取。"""
    if value is None:
        return None
    if value.startswith("/uploads/avatar/"):
        filename = value.removeprefix("/uploads/avatar/")
        if (
            not filename
            or filename in {".", ".."}
            or any(character in filename for character in "/\\%?#:")
            or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        ):
            raise ValueError("图片必须为规范本地URL或http/https外链")
        return value
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname)
        _ = parsed.port
    except ValueError:
        valid = False
    if not valid or any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("图片必须为规范本地URL或http/https外链")
    return value


def coordinate_schema(schema: dict[str, Any]) -> None:
    # Decimal输入只接受JSON数字，OpenAPI不能承诺字符串数字也被接受。
    choices = schema.get("anyOf", [])
    numeric = next((item for item in choices if item.get("type") == "number"), None)
    if numeric is not None:
        schema["anyOf"] = [{**numeric, "multipleOf": 0.000001}, {"type": "null"}]


class StorePatch(ApiModel):
    store_name: str = Field(default_factory=str, alias="storeName", min_length=1, max_length=64)
    store_type: int = Field(default=1, alias="storeType", strict=True, ge=1, le=2)
    city: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    store_phone: str | None = Field(default=None, alias="storePhone", max_length=20)
    store_image_url: str | None = Field(default=None, alias="storeImageUrl", max_length=255)
    store_introduction: str | None = Field(
        default=None, alias="storeIntroduction", max_length=20000
    )
    business_hours: str | None = Field(default=None, alias="businessHours", max_length=64)
    is_operating: int = Field(default=1, alias="isOperating", strict=True, ge=0, le=1)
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

    @field_validator(
        "store_name",
        "city",
        "district",
        "address",
        "store_phone",
        "store_image_url",
        "store_introduction",
        "business_hours",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("store_introduction")
    @classmethod
    def text_bytes(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode("utf-8")) > 65535:
            raise ValueError("门店简介UTF-8长度不得超过65535字节")
        return value

    @field_validator("store_image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        return image_url(value)

    @field_validator("store_lng", "store_lat", mode="before")
    @classmethod
    def numeric_coordinate(cls, value: Any) -> Any:
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int | float | Decimal)
        ):
            raise ValueError("坐标必须为数字")
        return value

    @model_validator(mode="after")
    def require_changes_and_coordinate_pair(self) -> StorePatch:
        if not self.model_fields_set:
            raise ValueError("至少需要提交一个允许修改的字段")
        submitted = self.model_fields_set & {"store_lng", "store_lat"}
        if submitted and (
            len(submitted) != 2 or (self.store_lng is None) != (self.store_lat is None)
        ):
            raise ValueError("经纬度必须成对提交有效数字或同时清空")
        return self


class StoreUsersQuery(PublicPageParams):
    role_id: Annotated[int, Field(ge=3, le=4)] | None = Field(default=None, alias="roleId")
    status: Literal["0", "1", "all"] = "1"

    @field_validator("role_id", mode="before")
    @classmethod
    def integer_role(cls, value: Any) -> Any:
        return None if value is None else decimal_integer(value)


class StoreCountsQuery(ApiModel):
    status: Literal["0", "1", "all"] = "1"


class StorePerson(ApiModel):
    user_id: int = Field(alias="userId")
    role_id: int = Field(alias="roleId")
    username: str
    real_name: str | None = Field(alias="realName")
    phone: str | None
    status: int
    level: int | None
    avatar_url: str | None = Field(alias="avatarUrl")
    join_time: datetime | None = Field(alias="joinTime")
    expire_date: date | None = Field(alias="expireDate")


class StoreUserCounts(ApiModel):
    total: int
    members: int
    coaches: int


def membership_datetime(value: Any) -> Any:
    if value is not None and not isinstance(value, str | datetime):
        raise ValueError("开卡时间必须为明确+08:00的ISO时间")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            raise ValueError("开卡时间必须为明确+08:00的ISO时间") from None
        if "T" not in value or parsed.utcoffset() != timedelta(hours=8):
            raise ValueError("开卡时间必须为明确+08:00的ISO时间")
    return value


def membership_date(value: Any) -> Any:
    if value is None or (isinstance(value, date) and not isinstance(value, datetime)):
        return value
    if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
        return value
    raise ValueError("到期日必须使用YYYY-MM-DD日期格式")


class MembershipUpdate(ApiModel):
    join_time: datetime | None = Field(alias="joinTime")
    expire_date: date | None = Field(alias="expireDate")

    @field_validator("join_time", mode="before")
    @classmethod
    def explicit_datetime(cls, value: Any) -> Any:
        return membership_datetime(value)

    @field_validator("join_time")
    @classmethod
    def shanghai_offset(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() != timedelta(hours=8):
            raise ValueError("开卡时间必须明确使用+08:00偏移")
        return value

    @field_validator("expire_date", mode="before")
    @classmethod
    def date_only(cls, value: Any) -> Any:
        return membership_date(value)

    @model_validator(mode="after")
    def date_order(self) -> MembershipUpdate:
        if (
            self.join_time is not None
            and self.expire_date is not None
            and self.expire_date < self.join_time.date()
        ):
            raise ValueError("到期日不得早于开卡日期")
        return self


class Membership(ApiModel):
    user_id: int = Field(alias="userId")
    join_time: datetime | None = Field(alias="joinTime")
    expire_date: date | None = Field(alias="expireDate")
