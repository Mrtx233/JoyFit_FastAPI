"""排期白名单、上海日期区间及服务器只读的有效时长快照。"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, ClassVar, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from app.schemas.common import ApiModel
from app.schemas.profile import _DATE_PATTERN, _nullable_text
from app.schemas.public_content import MAX_DATABASE_ID, PublicPageParams

SHANGHAI = ZoneInfo("Asia/Shanghai")
BodyId = Annotated[int, Field(strict=True, ge=1, le=MAX_DATABASE_ID)]
ScheduleStatus = Annotated[int, Field(strict=True, ge=0, le=1)]


def shanghai_today() -> date:
    return datetime.now(SHANGHAI).date()


def schedule_date(value: Any) -> Any:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str) and _DATE_PATTERN.fullmatch(value):
        return value
    raise ValueError("日期必须使用YYYY-MM-DD格式")


def schedule_start(value: Any) -> datetime:
    if isinstance(value, str):
        if "T" not in value:
            raise ValueError("开始时间必须为明确+08:00的ISO时间")
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise ValueError("开始时间必须为明确+08:00的ISO时间") from None
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(hours=8):
        raise ValueError("开始时间必须明确使用+08:00偏移")
    if value.hour not in {8, 10, 14, 16, 20} or any(
        (value.minute, value.second, value.microsecond)
    ):
        raise ValueError("开始时间只允许08:00、10:00、14:00、16:00或20:00")
    return value


class ScheduleDatesQuery(PublicPageParams):
    max_days: ClassVar[int] = 7
    from_date: date = Field(default_factory=shanghai_today, alias="fromDate")
    to_date: date | None = Field(default=None, alias="toDate")

    @field_validator("from_date", "to_date", mode="before")
    @classmethod
    def date_format(cls, value: Any) -> Any:
        return schedule_date(value)

    @model_validator(mode="after")
    def complete_date_range(self) -> ScheduleDatesQuery:
        if self.to_date is None:
            try:
                self.to_date = self.from_date + timedelta(days=6)
            except OverflowError:
                raise ValueError("日期区间超出有效日期范围") from None
        if not 0 <= (self.to_date - self.from_date).days < self.max_days:
            raise ValueError(f"闭日期区间必须为1至{self.max_days}天")
        return self


class ManagerSchedulesQuery(ScheduleDatesQuery):
    max_days: ClassVar[int] = 31
    status: Literal["0", "1", "all"] = "all"


class MemberSchedulesQuery(ScheduleDatesQuery):
    """本人课表固定只读当前门店正常排期，不接受status或storeId。"""


class ScheduleCreate(ApiModel):
    course_id: BodyId = Field(alias="courseId")
    coach_id: BodyId | None = Field(default=None, alias="coachId")
    course_date: date = Field(alias="courseDate")
    start_time: datetime = Field(alias="startTime")
    classroom_name: str | None = Field(default=None, alias="classroomName", max_length=64)
    status: ScheduleStatus = 1

    @field_validator("course_date", mode="before")
    @classmethod
    def date_format(cls, value: Any) -> Any:
        return schedule_date(value)

    @field_validator("start_time", mode="before")
    @classmethod
    def start_format(cls, value: Any) -> datetime:
        return schedule_start(value)

    @field_validator("classroom_name", mode="before")
    @classmethod
    def classroom_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @model_validator(mode="after")
    def same_date(self) -> ScheduleCreate:
        if self.course_date != self.start_time.date():
            raise ValueError("courseDate必须与startTime上海当地日期一致")
        return self


class SchedulePatch(ApiModel):
    course_id: BodyId = Field(default=1, alias="courseId")
    coach_id: BodyId | None = Field(default=None, alias="coachId")
    course_date: date = Field(default_factory=shanghai_today, alias="courseDate")
    start_time: datetime = Field(
        default_factory=lambda: datetime.combine(shanghai_today(), time(8), SHANGHAI),
        alias="startTime",
    )
    classroom_name: str | None = Field(default=None, alias="classroomName", max_length=64)
    status: ScheduleStatus = 1

    @field_validator("course_date", mode="before")
    @classmethod
    def date_format(cls, value: Any) -> Any:
        return schedule_date(value)

    @field_validator("start_time", mode="before")
    @classmethod
    def start_format(cls, value: Any) -> datetime:
        return schedule_start(value)

    @field_validator("classroom_name", mode="before")
    @classmethod
    def classroom_text(cls, value: Any) -> Any:
        return _nullable_text(value)

    @model_validator(mode="after")
    def require_change(self) -> SchedulePatch:
        if not self.model_fields_set:
            raise ValueError("至少需要提交一个允许修改的字段")
        if {"course_date", "start_time"} <= self.model_fields_set and (
            self.course_date != self.start_time.date()
        ):
            raise ValueError("courseDate必须与startTime上海当地日期一致")
        return self


class Schedule(ApiModel):
    schedule_id: int = Field(alias="scheduleId")
    store_id: int = Field(alias="storeId")
    course_id: int = Field(alias="courseId")
    course_name: str = Field(alias="courseName")
    coach_id: int | None = Field(alias="coachId")
    coach_name: str | None = Field(alias="coachName")
    course_date: date = Field(alias="courseDate")
    start_time: datetime = Field(alias="startTime")
    end_time: datetime = Field(alias="endTime")
    duration_minutes: int = Field(alias="durationMinutes")
    classroom_name: str | None = Field(alias="classroomName")
    status: int
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
