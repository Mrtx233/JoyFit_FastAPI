"""六大公共内容中的主数据；动作域没有状态字段，活动状态为展示字符串。"""

from datetime import date

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    DateOnly,
    TimestampMixin,
    date_check,
    datetime_check,
    integer_check,
    text_check,
)


class Slogan(Base):
    __tablename__ = "t_slogan_info"
    __table_args__ = (
        integer_check("slogan_id", 1),
        text_check("slogan_name", 64),
        text_check("slogan_content", 255),
        text_check("slogan_image_url", 255, nullable=True),
        integer_check("status", allowed=(0, 1)),
        Index("ix_t_slogan_info_public_page", "status", "slogan_id"),
        {"sqlite_autoincrement": True},
    )
    slogan_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slogan_name: Mapped[str] = mapped_column(String(64))
    slogan_content: Mapped[str] = mapped_column(String(255))
    slogan_image_url: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ActivityEvent(TimestampMixin, Base):
    __tablename__ = "t_activity_event"
    __table_args__ = (
        integer_check("event_id", 1),
        text_check("title", 255),
        date_check("event_date"),
        text_check("location", 255),
        text_check("status", 32),
        text_check("description", 20000, byte_limit=65535),
        text_check("tags", 255, nullable=True),
        text_check("prize", 100, nullable=True),
        text_check("scale", 100, nullable=True),
        datetime_check("created_at"),
        datetime_check("updated_at"),
        Index("ix_t_activity_event_page", "created_at", "event_id"),
        {"sqlite_autoincrement": True},
    )
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    event_date: Mapped[date] = mapped_column(DateOnly())
    location: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text)
    tags: Mapped[str | None] = mapped_column(String(255))
    prize: Mapped[str | None] = mapped_column(String(100))
    scale: Mapped[str | None] = mapped_column(String(100))


class ActionCategory(Base):
    __tablename__ = "t_action_category"
    __table_args__ = (
        integer_check("category_id", 1),
        text_check("category_name", 64),
        text_check("category_image_url", 255, nullable=True),
        {"sqlite_autoincrement": True},
    )
    category_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_name: Mapped[str] = mapped_column(String(64))
    category_image_url: Mapped[str | None] = mapped_column(String(255))


class Action(Base):
    __tablename__ = "t_action"
    __table_args__ = (
        integer_check("action_id", 1),
        text_check("action_name", 64),
        integer_check("category_id", 1),
        integer_check("action_difficulty", allowed=(1, 2, 3), nullable=True),
        text_check("action_image_url", 255, nullable=True),
        text_check("action_steps", 20000, nullable=True, byte_limit=65535),
        text_check("attention_points", 20000, nullable=True, byte_limit=65535),
        text_check("applicable_equipment", 255, nullable=True),
        integer_check("applicable_store_type", allowed=(1, 2, 3), nullable=True),
        Index("ix_t_action_filter", "category_id", "action_difficulty", "action_id"),
        Index("ix_t_action_difficulty_page", "action_difficulty", "action_id"),
        {"sqlite_autoincrement": True},
    )
    action_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action_name: Mapped[str] = mapped_column(String(64))
    category_id: Mapped[int] = mapped_column(
        ForeignKey("t_action_category.category_id", ondelete="RESTRICT")
    )
    action_difficulty: Mapped[int | None] = mapped_column(Integer)
    action_image_url: Mapped[str | None] = mapped_column(String(255))
    action_steps: Mapped[str | None] = mapped_column(Text)
    attention_points: Mapped[str | None] = mapped_column(Text)
    applicable_equipment: Mapped[str | None] = mapped_column(String(255))
    applicable_store_type: Mapped[int | None] = mapped_column(Integer)


class CourseCategory(Base):
    __tablename__ = "t_course_category"
    __table_args__ = (
        integer_check("category_id", 1),
        text_check("category_name", 64),
        text_check("category_url", 255, nullable=True),
        text_check("description", 500, nullable=True),
        integer_check("status", allowed=(0, 1)),
        Index("ix_t_course_category_public", "status", "category_id"),
        {"sqlite_autoincrement": True},
    )
    category_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_name: Mapped[str] = mapped_column(String(64))
    category_url: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class Course(Base):
    __tablename__ = "t_course"
    __table_args__ = (
        integer_check("course_id", 1),
        text_check("course_name", 64),
        integer_check("category_id", 1),
        integer_check("course_difficulty", allowed=(1, 2, 3), nullable=True),
        integer_check("duration_minutes", 1, 10000, nullable=True),
        integer_check("max_participants", 1, 10000, nullable=True),
        text_check("schedule_info", 20000, nullable=True, byte_limit=65535),
        text_check("description", 20000, nullable=True, byte_limit=65535),
        integer_check("status", allowed=(0, 1)),
        Index("ix_t_course_filter", "status", "category_id", "course_difficulty", "course_id"),
        Index("ix_t_course_public_page", "status", "course_id"),
        Index("ix_t_course_category", "category_id", "course_id"),
        {"sqlite_autoincrement": True},
    )
    course_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_name: Mapped[str] = mapped_column(String(64))
    category_id: Mapped[int] = mapped_column(
        ForeignKey("t_course_category.category_id", ondelete="RESTRICT")
    )
    course_difficulty: Mapped[int | None] = mapped_column(Integer)
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    max_participants: Mapped[int | None] = mapped_column(Integer)
    schedule_info: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
