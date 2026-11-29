"""在管理员的同一写事务内保护未来排期；不自行开启或提交事务。"""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import Course, CourseCategory
from app.models.base import utc_now
from app.repositories import schedule_guards as repository
from app.repositories.scheduling import has_schedule_conflict


def ensure_no_future_coach_schedules(session: Session, user_id: int) -> None:
    if repository.has_future_coach_schedules(session, user_id, utc_now()):
        raise ApiError(409, message="存在未来正常排期，请先调整或取消排期")


def ensure_no_future_category_schedules(session: Session, category_id: int) -> None:
    if repository.has_future_category_schedules(session, category_id, utc_now()):
        raise ApiError(409, message="存在未来正常排期，请先调整或取消排期")


def protect_course_update(session: Session, course: Course, changes: Mapping[str, Any]) -> None:
    """先计算全部新快照，再按整批最终区间检查；异常由调用方整体回滚。"""
    if not {"status", "category_id", "duration_minutes"} & changes.keys():
        return
    rows = repository.future_course_schedules(session, course.course_id, utc_now())
    if not rows:
        return
    category_id = changes.get("category_id", course.category_id)
    category = session.get(CourseCategory, category_id)
    if changes.get("status", course.status) != 1 or category is None or category.status != 1:
        raise ApiError(409, message="存在未来正常排期，请先调整或取消排期")
    if "duration_minutes" not in changes or changes["duration_minutes"] == course.duration_minutes:
        return
    duration = changes["duration_minutes"]
    duration = 120 if duration is None else duration
    if isinstance(duration, bool) or not isinstance(duration, int) or not 1 <= duration <= 10000:
        raise ApiError(400)
    try:
        ends = [(row, row.start_time + timedelta(minutes=duration)) for row in rows]
    except OverflowError:
        raise ApiError(400) from None
    for row, end_time in ends:
        row.duration_minutes = duration
        row.end_time = end_time
    # 全部快照同时flush后，每条查询才能看见同课其他排期的新结束时间。
    session.flush()
    for row in rows:
        if has_schedule_conflict(
            session,
            store_id=row.store_id,
            course_id=row.course_id,
            coach_id=row.coach_id,
            classroom_name=row.classroom_name,
            start_time=row.start_time,
            end_time=row.end_time,
            exclude_id=row.schedule_id,
        ):
            raise ApiError(409, message="课程时长变更将产生排期冲突，请先调整或取消排期")
