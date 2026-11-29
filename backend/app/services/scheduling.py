"""排课写锁内完成会话、归属、资源与冲突复核，事务由服务提交。"""

from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AccessRule, AuthenticatedUser, authenticate_user, check_access
from app.core.transactions import transaction
from app.models import Course, CourseCategory, StoreCourseSchedule, User
from app.models.base import utc_now
from app.repositories import scheduling as repository
from app.repositories.authorization import latest_user_store
from app.schemas.common import Page
from app.schemas.scheduling import (
    ManagerSchedulesQuery,
    MemberSchedulesQuery,
    Schedule,
    ScheduleCreate,
    SchedulePatch,
)
from app.services.manager import managed_store_id


def schedule_output(session: Session, row: StoreCourseSchedule) -> Schedule:
    course = session.get(Course, row.course_id)
    coach = session.get(User, row.coach_id) if row.coach_id is not None else None
    assert course is not None
    return Schedule.model_validate(
        {
            "scheduleId": row.schedule_id,
            "storeId": row.store_id,
            "courseId": row.course_id,
            "courseName": course.course_name,
            "coachId": row.coach_id,
            "coachName": (coach.real_name or coach.username) if coach is not None else None,
            "courseDate": row.course_date,
            "startTime": row.start_time,
            "endTime": row.end_time,
            "durationMinutes": row.duration_minutes,
            "classroomName": row.classroom_name,
            "status": row.status,
            "createdAt": row.created_at,
            "updatedAt": row.updated_at,
        }
    )


def list_manager_schedules(
    session: Session, principal: AuthenticatedUser, params: ManagerSchedulesQuery
) -> Page[Schedule]:
    store_id = managed_store_id(session, principal, "manager:select")
    rows, total = repository.schedule_rows(session, store_id, params, params.status)
    return Page[Schedule].from_records(
        [Schedule.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def list_my_store_schedules(
    session: Session, principal: AuthenticatedUser, params: MemberSchedulesQuery
) -> Page[Schedule]:
    check_access(principal, AccessRule.MEMBER_SCHEDULE)
    relation = latest_user_store(session, principal.user_id)
    rows, total = (
        repository.schedule_rows(session, relation.store_id, params, "1")
        if relation is not None and relation.store_id is not None
        else ([], 0)
    )
    return Page[Schedule].from_records(
        [Schedule.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def managed_schedule(session: Session, store_id: int, schedule_id: int) -> StoreCourseSchedule:
    row = session.get(StoreCourseSchedule, schedule_id)
    if row is None:
        raise ApiError(404)
    if row.store_id != store_id:
        raise ApiError(403)
    return row


def get_manager_schedule(
    session: Session, principal: AuthenticatedUser, schedule_id: int
) -> Schedule:
    store_id = managed_store_id(session, principal, "manager:select")
    return schedule_output(session, managed_schedule(session, store_id, schedule_id))


def validate_schedule_resources(
    session: Session, store_id: int, payload: ScheduleCreate
) -> tuple[int, datetime]:
    course = session.get(Course, payload.course_id)
    if course is None:
        raise ApiError(404)
    category = session.get(CourseCategory, course.category_id)
    if course.status != 1 or category is None or category.status != 1:
        raise ApiError(409)
    if payload.coach_id is not None:
        coach = session.get(User, payload.coach_id)
        if coach is None:
            raise ApiError(404)
        relation = latest_user_store(session, coach.user_id)
        if relation is None or relation.store_id != store_id:
            raise ApiError(403)
        if coach.status != 1 or coach.role_id != 4:
            raise ApiError(409)
    duration = course.duration_minutes if course.duration_minutes is not None else 120
    if not 1 <= duration <= 10000:
        raise ApiError(409)
    try:
        end_time = payload.start_time + timedelta(minutes=duration)
    except OverflowError:
        raise ApiError(400) from None
    return duration, end_time


def check_schedule_conflicts(
    session: Session,
    store_id: int,
    payload: ScheduleCreate,
    end_time: datetime,
    *,
    exclude_id: int | None = None,
) -> None:
    if payload.status == 1 and repository.has_schedule_conflict(
        session,
        store_id=store_id,
        course_id=payload.course_id,
        coach_id=payload.coach_id,
        classroom_name=payload.classroom_name,
        start_time=payload.start_time,
        end_time=end_time,
        exclude_id=exclude_id,
    ):
        raise ApiError(409)


def create_manager_schedule(
    session: Session, token: str, settings: Settings, payload: ScheduleCreate
) -> Schedule:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        store_id = managed_store_id(session, principal, "manager:schedule:create")
        duration, end_time = validate_schedule_resources(session, store_id, payload)
        check_schedule_conflicts(session, store_id, payload, end_time)
        row = StoreCourseSchedule(
            store_id=store_id,
            **payload.model_dump(),
            duration_minutes=duration,
            end_time=end_time,
        )
        session.add(row)
        session.flush()
        result = schedule_output(session, row)
    return result


def patch_manager_schedule(
    session: Session, token: str, settings: Settings, schedule_id: int, payload: SchedulePatch
) -> Schedule:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        store_id = managed_store_id(session, principal, "manager:schedule:update")
        row = managed_schedule(session, store_id, schedule_id)
        merged = {name: getattr(row, name) for name in ScheduleCreate.model_fields}
        merged.update(payload.model_dump(exclude_unset=True))
        try:
            complete = ScheduleCreate.model_validate(merged, by_name=True)
        except ValidationError:
            raise ApiError(400) from None
        duration, end_time = validate_schedule_resources(session, store_id, complete)
        if (
            row.start_time <= utc_now()
            and complete.course_id == row.course_id
            and complete.course_date == row.course_date
            and complete.start_time == row.start_time
        ):
            # 仅调整历史排期的教练/教室/状态不能把今天的课程时长写回历史。
            duration, end_time = row.duration_minutes, row.end_time
        check_schedule_conflicts(session, store_id, complete, end_time, exclude_id=schedule_id)
        for name, value in complete.model_dump().items():
            setattr(row, name, value)
        row.duration_minutes = duration
        row.end_time = end_time
        session.flush()
        result = schedule_output(session, row)
    return result


def delete_manager_schedule(
    session: Session, token: str, settings: Settings, schedule_id: int
) -> None:
    with transaction(session, immediate=True):
        principal = authenticate_user(session, token, settings)
        store_id = managed_store_id(session, principal, "manager:schedule:delete")
        row = managed_schedule(session, store_id, schedule_id)
        session.delete(row)
        session.flush()
