"""管理员安全账号/档案输入与读取；凭据仅允许显式创建。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import ConfigDict, Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from app.schemas.auth import SafeUser, _validate_password_bytes
from app.schemas.common import ApiModel
from app.schemas.manager import MembershipUpdate, membership_date, membership_datetime
from app.schemas.profile import Profile, ProfilePatch, Store, _nullable_text, _number_schema
from app.schemas.public_content import PositiveId, PublicPageParams, decimal_integer

BodyId = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
RoleId = Annotated[int, Field(strict=True, ge=1, le=4)]
Status = Annotated[int, Field(strict=True, ge=0, le=1)]


def _hide_patch_defaults(schema: dict[str, Any]) -> None:
    # 更新省略字段保留原值；不把内部占位默认值声明为请求默认。
    # 复制属性后过滤，避免原地修改其他模型可能复用的Schema片段。
    schema["properties"] = {
        name: {key: value for key, value in field_schema.items() if key != "default"}
        for name, field_schema in schema.get("properties", {}).items()
    }


class UserPatch(ApiModel):
    model_config = ConfigDict(json_schema_extra=_hide_patch_defaults)

    username: str = Field(default_factory=str, min_length=1, max_length=64)
    role_id: RoleId = Field(default=3, alias="roleId")
    real_name: str | None = Field(default=None, alias="realName", max_length=64)
    phone: str | None = Field(default=None, max_length=11)
    status: Status = 1

    @field_validator("username", "real_name", "phone", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value: str | None) -> str | None:
        return ProfilePatch.validate_phone(value)

    @model_validator(mode="after")
    def require_change(self) -> UserPatch:
        if not self.model_fields_set:
            raise ValueError("账号更新至少需要一个允许字段")
        return self


class UserCreate(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, repr=False)
    role_id: RoleId = Field(alias="roleId")
    real_name: str | None = Field(default=None, alias="realName", max_length=64)
    phone: str | None = Field(default=None, max_length=11)
    status: Status = 1

    @field_validator("username", "real_name", "phone", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value: str | None) -> str | None:
        return ProfilePatch.validate_phone(value)

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: str) -> str:
        return _validate_password_bytes(value)


class AdminProfileFields(ApiModel):
    level: int | None = Field(default=None, strict=True, ge=0, le=99)
    gender: int | None = Field(default=None, strict=True, ge=0, le=2)
    birthday: date | None = None
    height_cm: Decimal | None = Field(
        default=None,
        alias="heightCm",
        gt=0,
        le=300,
        decimal_places=2,
        json_schema_extra=_number_schema,
    )
    weight_kg: Decimal | None = Field(
        default=None,
        alias="weightKg",
        gt=0,
        le=Decimal("999.99"),
        decimal_places=2,
        json_schema_extra=_number_schema,
    )
    avatar_url: str | None = Field(default=None, alias="avatarUrl", max_length=255)
    intro: str | None = Field(default=None, max_length=20000)
    join_time: datetime | None = Field(default=None, alias="joinTime")
    expire_date: date | None = Field(default=None, alias="expireDate")

    @field_validator("avatar_url", "intro", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("birthday", mode="before")
    @classmethod
    def date_format(cls, value: Any) -> Any:
        return ProfilePatch.require_date_only(value)

    @field_validator("birthday")
    @classmethod
    def valid_birthday(cls, value: date | None) -> date | None:
        return ProfilePatch.birthday_not_future(value)

    @field_validator("height_cm", "weight_kg", mode="before")
    @classmethod
    def numeric_measurement(cls, value: Any) -> Any:
        return ProfilePatch.require_numeric_measurement(value)

    @field_validator("avatar_url")
    @classmethod
    def local_avatar(cls, value: str | None) -> str | None:
        return ProfilePatch.canonical_avatar_url(value)

    @field_validator("intro")
    @classmethod
    def text_bytes(cls, value: str | None) -> str | None:
        return ProfilePatch.validate_intro_bytes(value)

    @field_validator("join_time", mode="before")
    @classmethod
    def explicit_time(cls, value: Any) -> Any:
        return membership_datetime(value)

    @field_validator("join_time")
    @classmethod
    def time_offset(cls, value: datetime | None) -> datetime | None:
        return MembershipUpdate.shanghai_offset(value)

    @field_validator("expire_date", mode="before")
    @classmethod
    def date_only(cls, value: Any) -> Any:
        return membership_date(value)

    @model_validator(mode="after")
    def validate_order(self) -> AdminProfileFields:
        if (
            self.join_time is not None
            and self.expire_date is not None
            and self.expire_date < self.join_time.date()
        ):
            raise ValueError("到期日不得早于开卡日期")
        return self


class AdminProfilePatch(AdminProfileFields):
    model_config = ConfigDict(json_schema_extra=_hide_patch_defaults)

    @model_validator(mode="after")
    def require_change(self) -> AdminProfilePatch:
        if not self.model_fields_set:
            raise ValueError("档案更新至少需要一个允许字段")
        return self


class AdminUserCreate(ApiModel):
    user: UserCreate
    profile: AdminProfileFields = Field(default_factory=AdminProfileFields)


def _hide_unset_default(schema: dict[str, Any]) -> None:
    schema.pop("default", None)


class AdminUserPatch(ApiModel):
    user: UserPatch | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=_hide_unset_default
    )
    profile: AdminProfilePatch | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=_hide_unset_default
    )

    @field_validator("user", "profile", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("更新对象不能为null")
        return value

    @model_validator(mode="after")
    def require_change(self) -> AdminUserPatch:
        if not self.model_fields_set:
            raise ValueError("至少需要一个账号或档案更新对象")
        return self


class AdminUserBatchItem(AdminUserPatch):
    user_id: BodyId = Field(alias="userId")

    @model_validator(mode="after")
    def require_update(self) -> AdminUserBatchItem:
        if self.user is None and self.profile is None:
            raise ValueError("每项至少需要一个允许修改的字段")
        return self


class AdminUserBatch(ApiModel):
    items: list[AdminUserBatchItem] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_users(self) -> AdminUserBatch:
        if len({item.user_id for item in self.items}) != len(self.items):
            raise ValueError("批改userId不得重复")
        return self


class AssignStore(ApiModel):
    store_id: BodyId = Field(alias="storeId")


class StoreAssigned(ApiModel):
    user_id: int = Field(alias="userId")
    store_id: int = Field(alias="storeId")
    relation_id: int = Field(alias="relationId")


class AdminUser(ApiModel):
    user: SafeUser
    profile: Profile | None
    current_store: Store | None = Field(alias="currentStore")


class UsersQuery(PublicPageParams):
    role_id: Annotated[int, Field(ge=1, le=4)] | None = Field(default=None, alias="roleId")
    store_id: PositiveId | None = Field(default=None, alias="storeId")
    status: Literal["0", "1", "all"] = "all"

    @field_validator("role_id", mode="before")
    @classmethod
    def query_role(cls, value: Any) -> Any:
        return None if value is None else decimal_integer(value)


class CountsQuery(ApiModel):
    store_id: PositiveId | None = Field(default=None, alias="storeId")
    status: Literal["0", "1", "all"] = "all"


class RoleCount(ApiModel):
    role_id: int = Field(alias="roleId")
    count: int


class RoleCounts(ApiModel):
    total: int
    records: list[RoleCount]


class BatchUpdated(ApiModel):
    updated_count: int = Field(alias="updatedCount")
    records: list[AdminUser]


class ResourceCounts(ApiModel):
    slogans: int
    activities: int
    store_provinces: int = Field(alias="storeProvinces")
    stores: int
    action_categories: int = Field(alias="actionCategories")
    actions: int
    course_categories: int = Field(alias="courseCategories")
    courses: int


class Statistics(ApiModel):
    user_total: int = Field(alias="userTotal")
    role_counts: list[RoleCount] = Field(alias="roleCounts")
    resource_counts: ResourceCounts = Field(alias="resourceCounts")
