"""省份、门店与保留历史的人员门店关联。"""

from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    CreatedAtMixin,
    datetime_check,
    decimal_value,
    integer_check,
    scaled_integer,
    text_check,
)


class Province(Base):
    __tablename__ = "t_store_province"
    __table_args__ = (
        integer_check("province_id", 1),
        text_check("province_name", 64),
        integer_check("center_lng_x1e6", -180000000, 180000000, nullable=True),
        integer_check("center_lat_x1e6", -90000000, 90000000, nullable=True),
        CheckConstraint(
            "(center_lng_x1e6 IS NULL) = (center_lat_x1e6 IS NULL)", name="coordinate_pair"
        ),
        {"sqlite_autoincrement": True},
    )
    province_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    province_name: Mapped[str] = mapped_column(String(64))
    center_lng_x1e6: Mapped[int | None] = mapped_column(Integer)
    center_lat_x1e6: Mapped[int | None] = mapped_column(Integer)

    @property
    def center_lng(self) -> Decimal | None:
        return decimal_value(self.center_lng_x1e6, 1000000)

    @center_lng.setter
    def center_lng(self, value: Decimal | int | float | None) -> None:
        self.center_lng_x1e6 = scaled_integer(value, 1000000)

    @property
    def center_lat(self) -> Decimal | None:
        return decimal_value(self.center_lat_x1e6, 1000000)

    @center_lat.setter
    def center_lat(self, value: Decimal | int | float | None) -> None:
        self.center_lat_x1e6 = scaled_integer(value, 1000000)


class Store(Base):
    __tablename__ = "t_store"
    __table_args__ = (
        integer_check("store_id", 1),
        text_check("store_name", 64),
        integer_check("store_type", allowed=(1, 2)),
        integer_check("province_id", 1),
        text_check("province_name", 64, nullable=True),
        text_check("city", 64, nullable=True),
        text_check("district", 64, nullable=True),
        text_check("address", 255, nullable=True),
        text_check("store_phone", 20, nullable=True),
        text_check("store_image_url", 255, nullable=True),
        text_check("store_introduction", 20000, nullable=True, byte_limit=65535),
        text_check("business_hours", 64, nullable=True),
        integer_check("is_operating", allowed=(0, 1)),
        integer_check("store_lng_x1e6", -180000000, 180000000, nullable=True),
        integer_check("store_lat_x1e6", -90000000, 90000000, nullable=True),
        CheckConstraint(
            "(store_lng_x1e6 IS NULL) = (store_lat_x1e6 IS NULL)", name="coordinate_pair"
        ),
        Index("ix_t_store_public_page", "is_operating", "store_id"),
        Index("ix_t_store_province_type", "province_id", "store_type", "store_id"),
        Index("ix_t_store_type_page", "store_type", "store_id"),
        {"sqlite_autoincrement": True},
    )
    store_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_name: Mapped[str] = mapped_column(String(64))
    store_type: Mapped[int] = mapped_column(Integer)
    province_id: Mapped[int] = mapped_column(
        ForeignKey("t_store_province.province_id", ondelete="RESTRICT")
    )
    # 仅保留旧数据的可追溯冗余；对外名称由省份表JOIN派生，写服务同步维护。
    province_name: Mapped[str | None] = mapped_column(String(64))
    city: Mapped[str | None] = mapped_column(String(64))
    district: Mapped[str | None] = mapped_column(String(64))
    address: Mapped[str | None] = mapped_column(String(255))
    store_phone: Mapped[str | None] = mapped_column(String(20))
    store_image_url: Mapped[str | None] = mapped_column(String(255))
    store_introduction: Mapped[str | None] = mapped_column(Text)
    business_hours: Mapped[str | None] = mapped_column(String(64))
    is_operating: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    store_lng_x1e6: Mapped[int | None] = mapped_column(Integer)
    store_lat_x1e6: Mapped[int | None] = mapped_column(Integer)

    @property
    def store_lng(self) -> Decimal | None:
        return decimal_value(self.store_lng_x1e6, 1000000)

    @store_lng.setter
    def store_lng(self, value: Decimal | int | float | None) -> None:
        self.store_lng_x1e6 = scaled_integer(value, 1000000)

    @property
    def store_lat(self) -> Decimal | None:
        return decimal_value(self.store_lat_x1e6, 1000000)

    @store_lat.setter
    def store_lat(self, value: Decimal | int | float | None) -> None:
        self.store_lat_x1e6 = scaled_integer(value, 1000000)


class UserStore(CreatedAtMixin, Base):
    __tablename__ = "y_user_store"
    __table_args__ = (
        integer_check("id", 1),
        integer_check("user_id", 1),
        integer_check("role_id", allowed=(1, 2, 3, 4)),
        integer_check("store_id", 1, nullable=True),
        datetime_check("created_at"),
        Index("ix_y_user_store_user_latest", "user_id", "id"),
        Index("ix_y_user_store_store_latest", "store_id", "user_id", "id"),
        Index("ix_y_user_store_role", "role_id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    role_id: Mapped[int] = mapped_column(ForeignKey("sys_role.id", ondelete="RESTRICT"))
    store_id: Mapped[int | None] = mapped_column(
        ForeignKey("t_store.store_id", ondelete="RESTRICT")
    )
