"""本人资料、门店读取及凭据变更的严格输入/安全输出。"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import ConfigDict, Field, field_serializer, field_validator, model_validator

from app.models.base import SHANGHAI
from app.schemas.auth import SafeUser, _validate_password_bytes
from app.schemas.common import ApiModel

_PHONE_PATTERN = re.compile(r"^1[3-9][0-9]{9}$")
_DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_AVATAR_PREFIX = "/uploads/avatar/"


def _number_schema(schema: dict[str, Any]) -> None:
    """Decimal只接收JSON数字，移除Pydantic默认允许数字字符串的分支。"""
    choices = schema.get("anyOf")
    if not isinstance(choices, list):
        return
    decimal_choices = next(
        (
            choice.get("anyOf")
            for choice in choices
            if isinstance(choice, dict) and "anyOf" in choice
        ),
        choices,
    )
    if not isinstance(decimal_choices, list):
        return
    number = next(
        (
            choice
            for choice in decimal_choices
            if isinstance(choice, dict) and choice.get("type") == "number"
        ),
        None,
    )
    if number is not None:
        schema["anyOf"] = [{**number, "multipleOf": 0.01}, {"type": "null"}]


def _nullable_text(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = value.strip()
    if "\x00" in value:
        raise ValueError("文本不能包含空字符")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("文本必须为有效UTF-8文本") from None
    return value or None


class Profile(ApiModel):
    model_config = ConfigDict(validate_by_name=True)

    profile_id: int = Field(alias="profileId")
    user_id: int = Field(alias="userId")
    level: int | None
    gender: int | None
    birthday: date | None
    height_cm: Decimal | None = Field(alias="heightCm")
    weight_kg: Decimal | None = Field(alias="weightKg")
    avatar_url: str | None = Field(alias="avatarUrl")
    intro: str | None
    create_time: datetime | None = Field(alias="createTime")
    join_time: datetime | None = Field(alias="joinTime")
    expire_date: date | None = Field(alias="expireDate")

    @field_serializer("height_cm", "weight_kg")
    def serialize_measurement(self, value: Decimal | None) -> float | None:
        return None if value is None else float(value)


class ReauthProfile(ApiModel):
    user: SafeUser
    profile: Profile | None
    reauth_required: bool = Field(alias="reauthRequired")


class Store(ApiModel):
    model_config = ConfigDict(validate_by_name=True)

    store_id: int = Field(alias="storeId")
    store_name: str = Field(alias="storeName")
    store_type: int = Field(alias="storeType")
    province_id: int = Field(alias="provinceId")
    province_name: str = Field(alias="provinceName")
    city: str | None
    district: str | None
    address: str | None
    store_phone: str | None = Field(alias="storePhone")
    store_image_url: str | None = Field(alias="storeImageUrl")
    store_introduction: str | None = Field(alias="storeIntroduction")
    business_hours: str | None = Field(alias="businessHours")
    is_operating: int = Field(alias="isOperating")
    store_lng: Decimal | None = Field(alias="storeLng")
    store_lat: Decimal | None = Field(alias="storeLat")

    @field_serializer("store_lng", "store_lat")
    def serialize_coordinate(self, value: Decimal | None) -> float | None:
        return None if value is None else float(value)


class StoreRelation(ApiModel):
    model_config = ConfigDict(validate_by_name=True)

    id: int
    user_id: int = Field(alias="userId")
    role_id: int = Field(alias="roleId")
    store_id: int | None = Field(alias="storeId")
    created_at: datetime = Field(alias="createdAt")


class ProfilePatch(ApiModel):
    # 空字符串仅是未提交时的占位；显式null/空白拒绝，修改集合始终取fields_set。
    username: str = Field(
        default_factory=str,
        min_length=1,
        max_length=64,
    )
    real_name: str | None = Field(default=None, alias="realName", max_length=64)
    phone: str | None = Field(default=None, max_length=11)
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

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("real_name", "phone", "avatar_url", "intro", mode="before")
    @classmethod
    def normalize_nullable_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is not None and _PHONE_PATTERN.fullmatch(value) is None:
            raise ValueError("手机号格式无效")
        return value

    @field_validator("birthday", mode="before")
    @classmethod
    def require_date_only(cls, value: Any) -> Any:
        if value is None or (isinstance(value, date) and not isinstance(value, datetime)):
            return value
        if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
            return value
        raise ValueError("生日必须使用YYYY-MM-DD日期格式")

    @field_validator("birthday")
    @classmethod
    def birthday_not_future(cls, value: date | None) -> date | None:
        if value is not None and value > datetime.now(SHANGHAI).date():
            raise ValueError("生日不得晚于上海今日")
        return value

    @field_validator("height_cm", "weight_kg", mode="before")
    @classmethod
    def require_numeric_measurement(cls, value: Any) -> Any:
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int | float | Decimal)
        ):
            raise ValueError("身高和体重必须为数字")
        return value

    @field_validator("avatar_url")
    @classmethod
    def canonical_avatar_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        filename = value.removeprefix(_AVATAR_PREFIX)
        if (
            not value.startswith(_AVATAR_PREFIX)
            or not filename
            or filename in {".", ".."}
            or any(character in filename for character in "/\\%?#:")
            or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        ):
            raise ValueError("头像必须为规范的本地图片URL")
        return value

    @field_validator("intro")
    @classmethod
    def validate_intro_bytes(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode("utf-8")) > 65535:
            raise ValueError("简介UTF-8长度不得超过65535字节")
        return value

    @model_validator(mode="after")
    def require_changes(self) -> ProfilePatch:
        if not self.model_fields_set:
            raise ValueError("至少需要提交一个允许修改的字段")
        return self


class PasswordChange(ApiModel):
    old_password: str = Field(alias="oldPassword", repr=False)
    new_password: str = Field(alias="newPassword", min_length=6, repr=False)
    confirm_new_password: str = Field(alias="confirmNewPassword", repr=False)

    @field_validator("old_password", "new_password", "confirm_new_password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        return _validate_password_bytes(value)

    @model_validator(mode="after")
    def passwords_match(self) -> PasswordChange:
        if self.new_password != self.confirm_new_password:
            raise ValueError("两次输入的密码不一致")
        return self


class PasswordChanged(ApiModel):
    reauth_required: Literal[True] = Field(default=True, alias="reauthRequired")
