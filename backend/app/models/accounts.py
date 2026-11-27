"""账号、固定单角色授权、本人档案与持久会话吊销。"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.models.base import (
    Base,
    DateOnly,
    ShanghaiDateTime,
    UTCDateTime,
    date_check,
    datetime_check,
    decimal_value,
    integer_check,
    scaled_integer,
    text_check,
)


class Permission(Base):
    __tablename__ = "sys_permission"
    __table_args__ = (
        integer_check("id", 1),
        text_check("permission_code", 64),
        text_check("permission_name", 64),
        text_check("menu_path", 255, nullable=True),
        UniqueConstraint("permission_code", name="uq_sys_permission_code"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(64))
    permission_name: Mapped[str] = mapped_column(String(64))
    menu_path: Mapped[str | None] = mapped_column(String(255))


class Role(Base):
    __tablename__ = "sys_role"
    __table_args__ = (
        integer_check("id", allowed=(1, 2, 3, 4)),
        text_check("role_code", 64),
        text_check("role_name", 64),
        CheckConstraint(
            "(id = 1 AND role_code = 'ADMIN') OR (id = 2 AND role_code = 'MANAGER') "
            "OR (id = 3 AND role_code = 'USER') OR (id = 4 AND role_code = 'COACH')",
            name="fixed_role_identity",
        ),
        UniqueConstraint("role_code", name="uq_sys_role_code"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_code: Mapped[str] = mapped_column(String(64))
    role_name: Mapped[str] = mapped_column(String(64))


class RolePermission(Base):
    __tablename__ = "sys_role_permission"
    __table_args__ = (
        integer_check("id", 1),
        integer_check("role_id", allowed=(1, 2, 3, 4)),
        integer_check("permission_id", 1),
        UniqueConstraint("role_id", "permission_id", name="uq_sys_role_permission_pair"),
        Index("ix_sys_role_permission_permission", "permission_id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("sys_role.id", ondelete="RESTRICT"))
    permission_id: Mapped[int] = mapped_column(ForeignKey("sys_permission.id", ondelete="RESTRICT"))


class User(Base):
    __tablename__ = "sys_user"
    __table_args__ = (
        integer_check("user_id", 1),
        integer_check("role_id", allowed=(1, 2, 3, 4)),
        text_check("username", 64),
        text_check("username_key", 192),
        CheckConstraint("username = trim(username)", name="username_trimmed"),
        text_check("password", 128),
        text_check("real_name", 64, nullable=True),
        CheckConstraint(
            "phone IS NULL OR (typeof(phone) = 'text' AND length(phone) = 11 "
            "AND instr(phone, char(0)) = 0 "
            "AND substr(phone, 1, 1) = '1' "
            "AND substr(phone, 2, 1) IN ('3','4','5','6','7','8','9') "
            "AND phone NOT GLOB '*[^0-9]*')",
            name="phone_format",
        ),
        integer_check("status", allowed=(0, 1)),
        integer_check("auth_version", 1),
        UniqueConstraint("username_key", name="uq_sys_user_username_key"),
        UniqueConstraint("phone", name="uq_sys_user_phone"),
        Index("ix_sys_user_role_status", "role_id", "status", "user_id"),
        {"sqlite_autoincrement": True},
    )
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("sys_role.id", ondelete="RESTRICT"))
    username: Mapped[str] = mapped_column(String(64))
    username_key: Mapped[str] = mapped_column(String(192))
    password: Mapped[str] = mapped_column(String(128))
    real_name: Mapped[str | None] = mapped_column(String(64))
    phone: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    auth_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    @validates("username")
    def normalize_username(self, key: str, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("用户名必须为文本")
        display = value.strip()
        if not 1 <= len(display) <= 64 or "\x00" in display:
            raise ValueError("用户名长度必须为1至64字符")
        self.username_key = display.casefold()
        return display

    @validates("phone")
    def normalize_phone(self, key: str, value: str | None) -> str | None:
        return None if value is None or not value.strip() else value.strip()


class UserProfile(Base):
    __tablename__ = "sys_user_profile"
    __table_args__ = (
        integer_check("profile_id", 1),
        integer_check("user_id", 1),
        integer_check("level", 0, 99, nullable=True),
        integer_check("gender", allowed=(0, 1, 2), nullable=True),
        date_check("birthday", nullable=True),
        integer_check("height_cm_x100", 1, 30000, nullable=True),
        integer_check("weight_kg_x100", 1, 99999, nullable=True),
        text_check("avatar_url", 255, nullable=True),
        text_check("intro", 20000, nullable=True, byte_limit=65535),
        datetime_check("create_time", nullable=True),
        datetime_check("join_time", nullable=True),
        date_check("expire_date", nullable=True),
        CheckConstraint(
            "expire_date IS NULL OR join_time IS NULL OR expire_date >= substr(join_time, 1, 10)",
            name="membership_date_order",
        ),
        UniqueConstraint("user_id", name="uq_sys_user_profile_user"),
        {"sqlite_autoincrement": True},
    )
    profile_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    level: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[int | None] = mapped_column(Integer)
    birthday: Mapped[date | None] = mapped_column(DateOnly())
    height_cm_x100: Mapped[int | None] = mapped_column(Integer)
    weight_kg_x100: Mapped[int | None] = mapped_column(Integer)
    avatar_url: Mapped[str | None] = mapped_column(String(255))
    intro: Mapped[str | None] = mapped_column(Text)
    create_time: Mapped[datetime | None] = mapped_column(UTCDateTime())
    join_time: Mapped[datetime | None] = mapped_column(ShanghaiDateTime())
    expire_date: Mapped[date | None] = mapped_column(DateOnly())

    @property
    def height_cm(self) -> Decimal | None:
        return decimal_value(self.height_cm_x100, 100)

    @height_cm.setter
    def height_cm(self, value: Decimal | int | float | None) -> None:
        self.height_cm_x100 = scaled_integer(value, 100)

    @property
    def weight_kg(self) -> Decimal | None:
        return decimal_value(self.weight_kg_x100, 100)

    @weight_kg.setter
    def weight_kg(self, value: Decimal | int | float | None) -> None:
        self.weight_kg_x100 = scaled_integer(value, 100)


class TokenRevocation(Base):
    __tablename__ = "sys_token_revocation"
    __table_args__ = (
        CheckConstraint(
            "typeof(token_hash) = 'text' AND length(token_hash) = 64 "
            "AND instr(token_hash, char(0)) = 0 "
            "AND token_hash NOT GLOB '*[^0-9a-f]*'",
            name="sha256_hex",
        ),
        datetime_check("expires_at"),
        Index("ix_sys_token_revocation_expiry", "expires_at"),
    )
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
