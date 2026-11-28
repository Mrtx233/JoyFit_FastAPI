"""公共主数据的安全读取、详情404及统一分页输出。"""

from collections.abc import Sequence
from typing import cast

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import Store as StoreModel
from app.repositories import public_content as repository
from app.schemas.common import ApiModel, Page, PageParams
from app.schemas.public_content import (
    Action,
    ActionCategory,
    ActionQuery,
    Activity,
    Course,
    CourseCategory,
    CourseQuery,
    Province,
    PublicPageParams,
    Slogan,
    Store,
    StoreQuery,
)


def _page[T: ApiModel](
    schema: type[T], values: tuple[Sequence[object], int], params: PageParams
) -> Page[T]:
    records, total = values
    # 运行时也必须绑定具体Schema，避免Page[TypeVar]在响应重校验时丢失alias。
    page_type = cast(type[Page[T]], Page.__class_getitem__(schema))
    return page_type.from_records(
        [schema.model_validate(record, from_attributes=True, by_name=True) for record in records],
        total=total,
        page=params.page,
        size=params.size,
    )


def _detail[T: ApiModel](schema: type[T], record: object | None) -> T:
    if record is None:
        raise ApiError(404)
    return schema.model_validate(record, from_attributes=True, by_name=True)


def read_slogans(session: Session, params: PublicPageParams) -> Page[Slogan]:
    return _page(Slogan, repository.public_slogans(session, params), params)


def read_provinces(session: Session) -> list[Province]:
    return [
        Province.model_validate(row, from_attributes=True, by_name=True)
        for row in repository.public_provinces(session)
    ]


def _store(row: tuple[StoreModel, str]) -> Store:
    store, province_name = row
    return Store.model_validate(
        {
            name: province_name if name == "province_name" else getattr(store, name)
            for name in Store.model_fields
        },
        by_name=True,
    )


def read_stores(session: Session, params: StoreQuery) -> Page[Store]:
    records, total = repository.public_stores(session, params)
    return Page[Store].from_records(
        [_store(row) for row in records], total=total, page=params.page, size=params.size
    )


def read_store(session: Session, store_id: int) -> Store:
    record = repository.public_store(session, store_id)
    if record is None:
        raise ApiError(404)
    return _store(record)


def read_action_categories(session: Session) -> list[ActionCategory]:
    return [
        ActionCategory.model_validate(row, from_attributes=True, by_name=True)
        for row in repository.public_action_categories(session)
    ]


def read_actions(session: Session, params: ActionQuery) -> Page[Action]:
    return _page(Action, repository.public_actions(session, params), params)


def read_action(session: Session, action_id: int) -> Action:
    return _detail(Action, repository.public_action(session, action_id))


def read_course_categories(session: Session) -> list[CourseCategory]:
    return [
        CourseCategory.model_validate(row, from_attributes=True, by_name=True)
        for row in repository.public_course_categories(session)
    ]


def read_courses(session: Session, params: CourseQuery) -> Page[Course]:
    return _page(Course, repository.public_courses(session, params), params)


def read_course(session: Session, course_id: int) -> Course:
    return _detail(Course, repository.public_course(session, course_id))


def read_activities(session: Session, params: PublicPageParams) -> Page[Activity]:
    return _page(Activity, repository.public_activities(session, params), params)


def read_activity(session: Session, event_id: int) -> Activity:
    return _detail(Activity, repository.public_activity(session, event_id))
