"""注册、登录与认证响应 Schema。"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ApiModel


_PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


def _validate_password_bytes(password: str) -> str:
    try:
        size = len(password.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError("密码必须为有效UTF-8文本") from None
    if size > 72:
        raise ValueError("密码UTF-8长度不得超过72字节")
    return password


class RegisterRequest(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    password: str
    confirm_password: str
    phone: str = Field(min_length=11, max_length=11)
    real_name: str | None = Field(default=None, max_length=64)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        display = value.strip()
        if not 1 <= len(display) <= 64 or "\x00" in display:
            raise ValueError("用户名长度必须为1至64字符")
        return display

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < 6:
            raise ValueError("新密码至少需要6个字符")
        return _validate_password_bytes(value)

    @field_validator("confirm_password")
    @classmethod
    def validate_confirm_password_bytes(cls, value: str) -> str:
        return _validate_password_bytes(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        if _PHONE_PATTERN.fullmatch(value) is None:
            raise ValueError("手机号格式无效")
        return value

    @field_validator("real_name")
    @classmethod
    def normalize_real_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if "\x00" in normalized or len(normalized) > 64:
            raise ValueError("姓名长度不得超过64字符")
        return normalized or None

    @model_validator(mode="after")
    def passwords_match(self) -> RegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致")
        return self


class LoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=64)
    password: str

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        display = value.strip()
        if not 1 <= len(display) <= 64 or "\x00" in display:
            raise ValueError("用户名长度必须为1至64字符")
        return display

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        return _validate_password_bytes(value)


class SafeUser(ApiModel):
    user_id: int
    role_id: int
    username: str
    real_name: str | None
    phone: str | None
    status: int


class AuthSession(ApiModel):
    token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_at: datetime
    user: SafeUser
    permissions: list[str]
