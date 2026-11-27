"""课程排期及有效时长快照；跨行重叠由串行写服务检查。"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    DateOnly,
    ShanghaiDateTime,
    TimestampMixin,
    date_check,
    datetime_check,
    integer_check,
    text_check,
)


class StoreCourseSchedule(TimestampMixin, Base):
    __tablename__ = "t_store_course_schedule"
    __table_args__ = (
        integer_check("schedule_id", 1),
        integer_check("store_id", 1),
        integer_check("course_id", 1),
        integer_check("coach_id", 1, nullable=True),
        date_check("course_date"),
        datetime_check("start_time"),
        datetime_check("end_time"),
        integer_check("duration_minutes", 1, 10000),
        CheckConstraint("course_date = substr(start_time, 1, 10)", name="start_date_matches"),
        CheckConstraint(
            "substr(start_time, 12, 8) IN "
            "('08:00:00', '10:00:00', '14:00:00', '16:00:00', '20:00:00') "
            "AND substr(start_time, 20) = '.000000'",
            name="allowed_start_slot",
        ),
        CheckConstraint(
            "end_time > start_time AND substr(end_time, 20) = '.000000' "
            "AND datetime(start_time, '+' || duration_minutes || ' minutes') IS NOT NULL "
            "AND datetime(end_time) = datetime(start_time, '+' || duration_minutes || ' minutes')",
            name="duration_snapshot_matches",
        ),
        text_check("classroom_name", 64, nullable=True),
        integer_check("status", allowed=(0, 1)),
        datetime_check("created_at"),
        datetime_check("updated_at"),
        Index(
            "uq_t_store_course_schedule_active_start",
            "store_id",
            "course_id",
            "start_time",
            unique=True,
            sqlite_where=text("status = 1"),
        ),
        Index(
            "ix_t_store_course_schedule_store_date",
            "store_id",
            "course_date",
            "start_time",
            "schedule_id",
        ),
        Index(
            "ix_t_store_course_schedule_coach_conflict",
            "coach_id",
            "status",
            "start_time",
            "end_time",
        ),
        Index(
            "ix_t_store_course_schedule_room_conflict",
            "store_id",
            "classroom_name",
            "status",
            "start_time",
            "end_time",
        ),
        Index("ix_t_store_course_schedule_course_time", "course_id", "status", "start_time"),
        {"sqlite_autoincrement": True},
    )
    schedule_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("t_store.store_id", ondelete="RESTRICT"))
    course_id: Mapped[int] = mapped_column(ForeignKey("t_course.course_id", ondelete="RESTRICT"))
    coach_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.user_id", ondelete="RESTRICT")
    )
    course_date: Mapped[date] = mapped_column(DateOnly())
    start_time: Mapped[datetime] = mapped_column(ShanghaiDateTime())
    end_time: Mapped[datetime] = mapped_column(ShanghaiDateTime())
    duration_minutes: Mapped[int] = mapped_column(Integer)
    classroom_name: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
