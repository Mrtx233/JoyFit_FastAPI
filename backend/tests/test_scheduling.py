"""六项排课HTTP操作：正式迁移文件库、权限/归属及日期快照边界。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, Self

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from app.models import Course, CourseCategory, StoreCourseSchedule, User, UserStore
from app.models.base import SHANGHAI
from tests.test_manager import _data, _replace_grants
from tests.test_scheduling_concurrency import (
    SchedulingDatabase,
    _payload,
    _token,
)
from tests.test_scheduling_concurrency import (
    scheduling_database as scheduling_database,
)

_BASE = "/api/manager/store-course-schedules"
_ME = "/api/me/store-course-schedules"
_DATES = {"fromDate": "2035-01-01", "toDate": "2035-01-07"}
_FIELDS = {
    "scheduleId",
    "storeId",
    "courseId",
    "courseName",
    "coachId",
    "coachName",
    "courseDate",
    "startTime",
    "endTime",
    "durationMinutes",
    "classroomName",
    "status",
    "createdAt",
    "updatedAt",
}
_OPERATIONS = [
    ("GET", _BASE, None, "manager:select"),
    ("GET", f"{_BASE}/1", None, "manager:select"),
    ("POST", _BASE, _payload(day=2), "manager:schedule:create"),
    ("PATCH", f"{_BASE}/1", {"classroomName": "更名"}, "manager:schedule:update"),
    ("DELETE", f"{_BASE}/1", None, "manager:schedule:delete"),
]


def _headers(settings: Settings, user_id: int = 1) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


@pytest.fixture
def scheduling_app(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
) -> Iterator[tuple[TestClient, FastAPI]]:
    _, factory = scheduling_database
    with factory() as session, session.begin():
        session.add_all(
            User(
                user_id=user_id,
                role_id=role_id,
                username=f"ScheduleHttp{user_id}",
                password="合成不可登录密码散列",
                auth_version=1,
                status=1,
            )
            for user_id, role_id in ((7, 1), (8, 2), (9, 3), (10, 4))
        )
        session.add_all(
            [
                # 人员当前门店按最大id而非时间或冗余角色，先加旧店，再追加较早时间的新店。
                UserStore(
                    user_id=1, role_id=2, store_id=2, created_at=datetime(2030, 1, 1, tzinfo=UTC)
                ),
                UserStore(
                    user_id=1, role_id=3, store_id=1, created_at=datetime(2020, 1, 1, tzinfo=UTC)
                ),
            ]
        )
        for sid, store_id, course_id, hour, status in (
            (1, 1, 1, 8, 1),
            (2, 1, 2, 14, 0),
            (3, 2, 1, 8, 1),
        ):
            start = datetime(2035, 1, 1, hour, tzinfo=SHANGHAI)
            duration = 120 if course_id == 1 else 90
            session.add(
                StoreCourseSchedule(
                    schedule_id=sid,
                    store_id=store_id,
                    course_id=course_id,
                    coach_id=None,
                    course_date=start.date(),
                    start_time=start,
                    end_time=start + timedelta(minutes=duration),
                    duration_minutes=duration,
                    classroom_name=f"合成教室{sid}",
                    status=status,
                )
            )
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
@pytest.mark.parametrize("credential", ["anonymous", "malformed", "expired"])
def test_schedule_endpoints_require_current_authentication(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
    credential: str,
) -> None:
    client, _ = scheduling_app
    token = _token(settings)
    if credential == "expired":
        from tests.test_manager import _token as expired_token

        token = expired_token(settings, 1, expired=True)
    headers = (
        {}
        if credential == "anonymous"
        else {"Authorization": f"Bearer {'invalid' if credential == 'malformed' else token}"}
    )
    _data(client.request(method, path, headers=headers, json=payload), 401)


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
@pytest.mark.parametrize(("user_id", "role_id"), [(7, 1), (6, 3), (2, 4)])
def test_manager_permissions_cannot_escape_role_partition(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
    user_id: int,
    role_id: int,
) -> None:
    client, application = scheduling_app
    _replace_grants(application, role_id, {code})
    _data(client.request(method, path, headers=_headers(settings, user_id), json=payload), 403)


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
def test_exact_schedule_permissions_are_independent_of_select(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
) -> None:
    client, application = scheduling_app
    _replace_grants(application, 2, {code})
    _data(client.request(method, path, headers=_headers(settings), json=payload))
    _replace_grants(application, 2, {"manager:self:update", "profile:all"})
    _data(client.request(method, path, headers=_headers(settings), json=payload), 403)


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
@pytest.mark.parametrize("binding", ["none", "latest_null"])
def test_manager_requires_current_store_without_historical_fallback(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
    binding: str,
) -> None:
    client, application = scheduling_app
    user_id = 8
    if binding == "latest_null":
        user_id = 1
        with Session(application.state.engine) as session, session.begin():
            session.add(UserStore(user_id=1, role_id=2, store_id=None))
    _data(client.request(method, path, headers=_headers(settings, user_id), json=payload), 403)


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
@pytest.mark.parametrize(("sid", "status"), [(3, 403), (999, 404)])
def test_detail_patch_and_delete_enforce_current_store_and_existence(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    sid: int,
    status: int,
) -> None:
    client, _ = scheduling_app
    _data(
        client.request(
            method,
            f"{_BASE}/{sid}",
            headers=_headers(settings),
            json={"status": 0} if method == "PATCH" else None,
        ),
        status,
    )


def test_manager_and_member_page_filter_safe_fields_and_real_database_pagination(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = scheduling_app
    sql: list[str] = []

    def observe(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        sql.append(statement)

    event.listen(application.state.engine, "before_cursor_execute", observe)
    try:
        page = _data(
            client.get(_BASE, headers=_headers(settings), params={**_DATES, "page": 2, "size": 1})
        )
    finally:
        event.remove(application.state.engine, "before_cursor_execute", observe)
    assert page["total"] == 2 and page["totalPages"] == 2
    assert [row["scheduleId"] for row in page["records"]] == [2]
    assert set(page["records"][0]) == _FIELDS
    assert any("LIMIT" in statement and "OFFSET" in statement for statement in sql)
    assert any("count(" in statement.lower() for statement in sql)
    assert not any(statement.startswith(("UPDATE", "INSERT", "DELETE")) for statement in sql)
    for status, expected in (("all", [1, 2]), ("1", [1]), ("0", [2])):
        page = _data(
            client.get(_BASE, headers=_headers(settings), params={**_DATES, "status": status})
        )
        assert [row["scheduleId"] for row in page["records"]] == expected
    for user_id in (2, 6):
        page = _data(client.get(_ME, headers=_headers(settings, user_id), params=_DATES))
        assert [row["scheduleId"] for row in page["records"]] == [1]
        assert all(row["status"] == 1 and row["storeId"] == 1 for row in page["records"])
    empty = _data(
        client.get(_BASE, headers=_headers(settings), params={**_DATES, "page": 10**50, "size": 1})
    )
    assert empty["records"] == [] and empty["total"] == 2


@pytest.mark.parametrize(("user_id", "role_id"), [(1, 2), (7, 1)])
def test_member_schedule_role_guard_even_when_misgranted(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
) -> None:
    client, application = scheduling_app
    _replace_grants(application, role_id, {"member:select"})
    _data(client.get(_ME, headers=_headers(settings, user_id)), 403)


@pytest.mark.parametrize("user_id", [2, 6])
def test_member_schedule_does_not_inherit_profile_permission(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
) -> None:
    client, application = scheduling_app
    role_id = 4 if user_id == 2 else 3
    _replace_grants(application, role_id, {"profile:all"})
    _data(client.get(_ME, headers=_headers(settings, user_id)), 403)
    _replace_grants(application, role_id, {"member:select"})
    _data(client.get(_ME, headers=_headers(settings, user_id)))


@pytest.mark.parametrize("binding", ["none", "latest_null", "transfer"])
def test_member_reads_only_latest_store_or_empty_page(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    binding: str,
) -> None:
    client, application = scheduling_app
    user_id = 9
    expected: list[int] = []
    if binding != "none":
        user_id = 6
        with Session(application.state.engine) as session, session.begin():
            session.add(
                UserStore(user_id=6, role_id=3, store_id=None if binding == "latest_null" else 2)
            )
        if binding == "transfer":
            expected = [3]
    page = _data(client.get(_ME, headers=_headers(settings, user_id), params=_DATES))
    assert [row["scheduleId"] for row in page["records"]] == expected


@pytest.mark.parametrize("hour", [8, 10, 14, 16, 20])
@pytest.mark.parametrize(("course_id", "duration"), [(2, 90), (3, 780), (4, 120)])
def test_create_uses_course_duration_and_server_snapshots_for_all_allowed_slots(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    hour: int,
    course_id: int,
    duration: int,
) -> None:
    client, _ = scheduling_app
    created = _data(
        client.post(
            _BASE,
            headers=_headers(settings),
            json=_payload(
                course_id=course_id,
                day=3,
                hour=hour,
            ),
        )
    )
    assert set(created) == _FIELDS and created["storeId"] == 1
    assert created["durationMinutes"] == duration
    assert datetime.fromisoformat(created["endTime"]) - datetime.fromisoformat(
        created["startTime"]
    ) == timedelta(minutes=duration)
    assert created["startTime"].endswith("+08:00") and created["endTime"].endswith("+08:00")
    assert created["createdAt"].endswith("Z") and created["updatedAt"].endswith("Z")


def test_create_defaults_patch_omissions_null_clearing_cancellation_and_actual_delete(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = scheduling_app
    payload = {"courseId": 2, "courseDate": "2035-01-02", "startTime": "2035-01-02T08:00:00+08:00"}
    created = _data(client.post(_BASE, headers=_headers(settings), json=payload))
    assert (
        created["coachId"] is None and created["classroomName"] is None and created["status"] == 1
    )
    sid = created["scheduleId"]
    changed = _data(
        client.patch(
            f"{_BASE}/{sid}",
            headers=_headers(settings),
            json={"coachId": 2, "classroomName": "  新教室  "},
        )
    )
    assert changed["classroomName"] == "新教室" and changed["coachId"] == 2
    assert all(
        changed[key] == created[key]
        for key in ("courseId", "courseDate", "startTime", "endTime", "status")
    )
    cleared = _data(
        client.patch(
            f"{_BASE}/{sid}",
            headers=_headers(settings),
            json={"coachId": None, "classroomName": "  ", "status": 0},
        )
    )
    assert (
        cleared["coachId"] is None and cleared["classroomName"] is None and cleared["status"] == 0
    )
    _data(client.delete(f"{_BASE}/{sid}", headers=_headers(settings)))
    _data(client.get(f"{_BASE}/{sid}", headers=_headers(settings)), 404)
    _data(client.delete(f"{_BASE}/{sid}", headers=_headers(settings)), 404)


def test_historical_snapshot_does_not_drift_when_only_room_or_status_changes(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = scheduling_app
    payload = _payload(day=3)
    payload.update(courseDate="2020-01-03", startTime="2020-01-03T08:00:00+08:00")
    created = _data(client.post(_BASE, headers=_headers(settings), json=payload))
    with Session(application.state.engine) as session, session.begin():
        course = session.get(Course, 1)
        assert course is not None
        course.duration_minutes = 180
    changed = _data(
        client.patch(
            f"{_BASE}/{created['scheduleId']}",
            headers=_headers(settings),
            json={"classroomName": "历史改名", "status": 0},
        )
    )
    assert changed["durationMinutes"] == 120 and changed["endTime"] == created["endTime"]


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"courseId": 999}, 404),
        ({"coachId": 999}, 404),
        ({"coachId": 5}, 403),
        ({"coachId": 6}, 409),
        ({"course_disabled": True}, 409),
        ({"category_disabled": True}, 409),
        ({"coach_disabled": True}, 409),
        ({"coach_latest_null": True}, 403),
    ],
)
def test_create_checks_current_resource_status_role_and_store(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    change: dict[str, Any],
    status: int,
) -> None:
    client, application = scheduling_app
    payload = _payload(day=3)
    with Session(application.state.engine) as session, session.begin():
        if change.get("course_disabled"):
            course = session.get(Course, 1)
            assert course is not None
            course.status = 0
        elif change.get("category_disabled"):
            category = session.get(CourseCategory, 1)
            assert category is not None
            category.status = 0
        elif change.get("coach_disabled"):
            coach = session.get(User, 2)
            assert coach is not None
            coach.status = 0
        elif change.get("coach_latest_null"):
            session.add(UserStore(user_id=2, role_id=4, store_id=None))
        else:
            payload.update(change)
    _data(client.post(_BASE, headers=_headers(settings), json=payload), status)
    with Session(application.state.engine) as session:
        assert set(session.scalars(select(StoreCourseSchedule.schedule_id))) == {1, 2, 3}


_INVALID_FIELDS: list[dict[str, Any]] = [
    {"courseId": None},
    {"courseId": True},
    {"courseId": "1"},
    {"courseId": 0},
    {"courseId": 2**63},
    {"coachId": True},
    {"coachId": "2"},
    {"coachId": 0},
    {"status": None},
    {"status": True},
    {"status": "1"},
    {"status": 2},
    {"classroomName": 3},
    {"classroomName": "x" * 65},
    {"classroomName": "a\x00b"},
    {"classroomName": "\ud800"},
    {"courseDate": None},
    {"courseDate": "2035-1-01"},
    {"courseDate": "2035-02-30"},
    {"courseDate": 1},
    {"startTime": None},
    {"startTime": 1},
    {"startTime": "2035-01-01T08:00:00Z"},
    {"startTime": "2035-01-01T08:00:00"},
    {"startTime": "2035-01-01 08:00:00+08:00"},
    {"startTime": "2035-01-01T09:00:00+08:00"},
    {"startTime": "2035-01-01T08:01:00+08:00"},
    {"startTime": "2035-01-01T08:00:01+08:00"},
    {"startTime": "2035-01-01T08:00:00.000001+08:00"},
    {"storeId": 2},
    {"scheduleId": 1},
    {"durationMinutes": 120},
    {"endTime": "2035-01-01T10:00:00+08:00"},
    {"createdAt": "2026-01-01T00:00:00Z"},
    {"course_id": 1},
    {"unexpected": 1},
]


@pytest.mark.parametrize("change", _INVALID_FIELDS)
@pytest.mark.parametrize("operation", ["create", "patch"])
def test_strict_schedule_inputs_fail_atomically(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    change: dict[str, Any],
    operation: str,
) -> None:
    client, _ = scheduling_app
    before = _data(client.get(f"{_BASE}/1", headers=_headers(settings)))
    payload = {**_payload(), **change} if operation == "create" else change
    response = client.request(
        "POST" if operation == "create" else "PATCH",
        _BASE if operation == "create" else f"{_BASE}/1",
        headers={**_headers(settings), "Content-Type": "application/json"},
        content=json.dumps(payload, ensure_ascii=True),
    )
    _data(response, 400)
    assert _data(client.get(f"{_BASE}/1", headers=_headers(settings))) == before


@pytest.mark.parametrize(
    "payload", [{}, {"courseDate": "2035-01-02"}, {"startTime": "2035-01-02T08:00:00+08:00"}]
)
def test_patch_validates_merged_object_without_silently_moving_preserved_date_or_time(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = scheduling_app
    _data(client.patch(f"{_BASE}/1", headers=_headers(settings), json=payload), 400)
    row = _data(client.get(f"{_BASE}/1", headers=_headers(settings)))
    assert row["courseDate"] == "2035-01-01" and row["startTime"] == "2035-01-01T08:00:00+08:00"


@pytest.mark.parametrize("path", [_BASE, _ME])
@pytest.mark.parametrize(
    "query",
    [
        {"fromDate": "2035-01-08", "toDate": "2035-01-01"},
        {"fromDate": "2035-1-01"},
        {"fromDate": "2035-02-30"},
        {"toDate": "null"},
        {"page": 0},
        {"size": 0},
        {"size": 201},
        {"page": "1.0"},
        {"size": "1e1"},
        {"page": "true"},
        {"storeId": 1},
        {"userId": 1},
        {"from_date": "2035-01-01"},
        {"fromDate": "9999-12-31"},
    ],
)
def test_date_page_and_query_whitelist_validation(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    path: str,
    query: dict[str, Any],
) -> None:
    client, _ = scheduling_app
    _data(client.get(path, headers=_headers(settings, 6 if path == _ME else 1), params=query), 400)


def test_date_window_boundaries_defaults_duplicate_queries_and_empty_body_contract(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = scheduling_app
    # 仅传fromDate时，由服务器补出包含起点的七天闭区间。
    assert (
        _data(client.get(_ME, headers=_headers(settings, 6), params={"fromDate": "2035-01-01"}))[
            "total"
        ]
        == 1
    )
    for path, user_id, last in ((_ME, 6, "2035-01-07"), (_BASE, 1, "2035-01-31")):
        _data(
            client.get(
                path,
                headers=_headers(settings, user_id),
                params={"fromDate": "2035-01-01", "toDate": last},
            )
        )
        beyond = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
        _data(
            client.get(
                path,
                headers=_headers(settings, user_id),
                params={"fromDate": "2035-01-01", "toDate": beyond},
            ),
            400,
        )
        _data(
            client.get(
                path, headers=_headers(settings, user_id), params=[("size", "1"), ("size", "2")]
            ),
            400,
        )
        _data(client.request("GET", path, headers=_headers(settings, user_id), json={"x": 1}), 400)
    _data(client.get(_ME, headers=_headers(settings, 6), params={"status": "all"}), 400)
    _data(client.delete(f"{_BASE}/1", headers=_headers(settings), params={"storeId": 2}), 400)
    _data(client.request("DELETE", f"{_BASE}/1", headers=_headers(settings), json={"x": 1}), 400)


def test_default_seven_day_window_recomputes_shanghai_today_on_every_request(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = scheduling_app
    current = [datetime(2035, 1, 1, 23, 59, tzinfo=SHANGHAI)]

    class BusinessDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp(current[0].timestamp(), tz)

    monkeypatch.setattr("app.schemas.scheduling.datetime", BusinessDatetime)
    assert _data(client.get(_ME, headers=_headers(settings, 6)))["total"] == 1
    current[0] = datetime(2035, 1, 2, 0, 1, tzinfo=SHANGHAI)
    assert _data(client.get(_ME, headers=_headers(settings, 6)))["total"] == 0


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
@pytest.mark.parametrize("invalid_id", ["0", "-1", "1.0", "true", str(2**63)])
def test_schedule_paths_reject_non_database_ids(
    scheduling_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    invalid_id: str,
) -> None:
    client, _ = scheduling_app
    _data(
        client.request(
            method,
            f"{_BASE}/{invalid_id}",
            headers=_headers(settings),
            json={"status": 0} if method == "PATCH" else None,
        ),
        400,
    )
