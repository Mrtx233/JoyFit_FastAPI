"""排期安全投影、数据库分页和跨日期的半开区间冲突查询。"""

from datetime import datetime

from sqlalchemy import RowMapping, and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import Course, StoreCourseSchedule, User
from app.repositories.pagination import page_rows
from app.schemas.scheduling import ScheduleDatesQuery


def schedule_rows(
    session: Session, store_id: int, params: ScheduleDatesQuery, status: str
) -> tuple[list[RowMapping], int]:
    statement = (
        select(
            StoreCourseSchedule.schedule_id,
            StoreCourseSchedule.store_id,
            StoreCourseSchedule.course_id,
            Course.course_name,
            StoreCourseSchedule.coach_id,
            func.coalesce(User.real_name, User.username).label("coach_name"),
            StoreCourseSchedule.course_date,
            StoreCourseSchedule.start_time,
            StoreCourseSchedule.end_time,
            StoreCourseSchedule.duration_minutes,
            StoreCourseSchedule.classroom_name,
            StoreCourseSchedule.status,
            StoreCourseSchedule.created_at,
            StoreCourseSchedule.updated_at,
        )
        .join(Course, Course.course_id == StoreCourseSchedule.course_id)
        .outerjoin(User, User.user_id == StoreCourseSchedule.coach_id)
        .where(
            StoreCourseSchedule.store_id == store_id,
            StoreCourseSchedule.course_date >= params.from_date,
            StoreCourseSchedule.course_date <= params.to_date,
        )
        .order_by(
            StoreCourseSchedule.course_date.asc(),
            StoreCourseSchedule.start_time.asc(),
            StoreCourseSchedule.schedule_id.asc(),
        )
    )
    if status != "all":
        statement = statement.where(StoreCourseSchedule.status == int(status))
    rows, total = page_rows(session, statement, params)
    return [row._mapping for row in rows], total


def has_schedule_conflict(
    session: Session,
    *,
    store_id: int,
    course_id: int,
    coach_id: int | None,
    classroom_name: str | None,
    start_time: datetime,
    end_time: datetime,
    exclude_id: int | None = None,
) -> bool:
    overlap = and_(
        StoreCourseSchedule.start_time < end_time,
        StoreCourseSchedule.end_time > start_time,
    )
    conditions = [
        and_(
            StoreCourseSchedule.store_id == store_id,
            StoreCourseSchedule.course_id == course_id,
            StoreCourseSchedule.start_time == start_time,
        )
    ]
    if coach_id is not None:
        conditions.append(and_(StoreCourseSchedule.coach_id == coach_id, overlap))
    if classroom_name is not None:
        conditions.append(
            and_(
                StoreCourseSchedule.store_id == store_id,
                StoreCourseSchedule.classroom_name == classroom_name,
                overlap,
            )
        )
    statement = select(StoreCourseSchedule.schedule_id).where(
        StoreCourseSchedule.status == 1, or_(*conditions)
    )
    if exclude_id is not None:
        statement = statement.where(StoreCourseSchedule.schedule_id != exclude_id)
    return session.scalar(statement.limit(1)) is not None
