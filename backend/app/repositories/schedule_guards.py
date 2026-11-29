"""管理员主数据变化所影响的未来正常排期查询，不提交事务。"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course, StoreCourseSchedule
from app.models.base import SHANGHAI


def future_course_schedules(
    session: Session, course_id: int, now: datetime
) -> list[StoreCourseSchedule]:
    return list(
        session.scalars(
            select(StoreCourseSchedule)
            .where(
                StoreCourseSchedule.course_id == course_id,
                StoreCourseSchedule.status == 1,
                StoreCourseSchedule.start_time > now.astimezone(SHANGHAI),
            )
            .order_by(StoreCourseSchedule.schedule_id.asc())
        )
    )


def has_future_coach_schedules(session: Session, user_id: int, now: datetime) -> bool:
    return (
        session.scalar(
            select(StoreCourseSchedule.schedule_id)
            .where(
                StoreCourseSchedule.coach_id == user_id,
                StoreCourseSchedule.status == 1,
                StoreCourseSchedule.start_time > now.astimezone(SHANGHAI),
            )
            .limit(1)
        )
        is not None
    )


def has_future_category_schedules(session: Session, category_id: int, now: datetime) -> bool:
    return (
        session.scalar(
            select(StoreCourseSchedule.schedule_id)
            .join(Course, Course.course_id == StoreCourseSchedule.course_id)
            .where(
                Course.category_id == category_id,
                StoreCourseSchedule.status == 1,
                StoreCourseSchedule.start_time > now.astimezone(SHANGHAI),
            )
            .limit(1)
        )
        is not None
    )
