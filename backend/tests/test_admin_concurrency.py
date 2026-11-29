"""管理员业务在正式文件 SQLite 上的原子事务、跨连接竞争与未来排期保护。"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from time import monotonic
from typing import Any, Self, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Table, delete, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.transactions import TransactionStateError
from app.db.engine import create_sqlite_engine
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import (
    Course,
    CourseCategory,
    Permission,
    RolePermission,
    StoreCourseSchedule,
    TokenRevocation,
    User,
    UserProfile,
    UserStore,
)
from app.models.base import SHANGHAI
from app.schemas.admin_content import CourseCategoryPatch, CoursePatch
from app.schemas.admin_users import AdminUserBatch, AdminUserCreate, AdminUserPatch, AssignStore
from app.schemas.scheduling import ScheduleCreate
from app.services.admin_content import update_resource
from app.services.admin_users import (
    assign_store,
    batch_users,
    create_user,
    deactivate_user,
    patch_user,
)
from app.services.auth import token_digest
from app.services.scheduling import create_manager_schedule
from tests.test_scheduling_concurrency import SchedulingDatabase, _payload, _token
from tests.test_scheduling_concurrency import scheduling_database as scheduling_database

_OPERATIONS = ["create", "patch", "batch", "deactivate", "assign", "course", "category"]


@pytest.fixture
def admin_database(scheduling_database: SchedulingDatabase) -> Iterator[SchedulingDatabase]:
    engine, factory = scheduling_database
    with factory() as session, session.begin():
        session.add_all(
            User(
                user_id=user_id,
                role_id=1,
                username=f"SyntheticAdminTransaction{user_id}",
                password="合成不可登录管理员事务夹具",
                status=1,
                auth_version=1,
            )
            for user_id in (10, 11)
        )
        session.add(UserProfile(user_id=6, intro="合成原简介", level=1))
        session.add(CourseCategory(category_id=2, category_name="合成停用分类", status=0))
    yield engine, factory


def _snapshot(factory: sessionmaker[Session]) -> dict[str, list[tuple[Any, ...]]]:
    with factory() as session:
        tables = [
            cast(Table, User.__table__),
            cast(Table, UserProfile.__table__),
            cast(Table, UserStore.__table__),
            cast(Table, Course.__table__),
            cast(Table, CourseCategory.__table__),
            cast(Table, StoreCourseSchedule.__table__),
        ]
        return {
            table.name: [
                tuple(row)
                for row in session.execute(table.select().order_by(*table.primary_key.columns))
            ]
            for table in tables
        }


def _call(operation: str, session: Session, token: str, settings: Settings) -> Any:
    if operation == "create":
        return create_user(
            session,
            token,
            settings,
            AdminUserCreate.model_validate(
                {
                    "user": {
                        "username": "SyntheticAtomicCreated",
                        "password": secrets.token_urlsafe(12),
                        "roleId": 3,
                    },
                    "profile": {"intro": "合成创建简介", "level": 2},
                }
            ),
        )
    if operation == "patch":
        return patch_user(
            session,
            token,
            settings,
            6,
            AdminUserPatch.model_validate(
                {"user": {"realName": "合成更新姓名"}, "profile": {"intro": None}}
            ),
        )
    if operation == "batch":
        return batch_users(
            session,
            token,
            settings,
            AdminUserBatch.model_validate(
                {
                    "items": [
                        {
                            "userId": 6,
                            "user": {"realName": "合成批改姓名"},
                            "profile": {"intro": None},
                        },
                        {"userId": 3, "profile": {"level": 7}},
                    ]
                }
            ),
        )
    if operation == "deactivate":
        return deactivate_user(session, token, settings, 6)
    if operation == "assign":
        return assign_store(session, token, settings, 6, AssignStore.model_validate({"storeId": 2}))
    if operation == "course":
        return update_resource(
            session,
            token,
            settings,
            "courses",
            1,
            CoursePatch.model_validate({"courseName": "合成课程更新", "durationMinutes": 180}),
        )
    return update_resource(
        session,
        token,
        settings,
        "course-categories",
        1,
        CourseCategoryPatch.model_validate({"description": "合成分类更新"}),
    )


def _application(settings: Settings) -> FastAPI:
    from app.api.admin_content import router as content_router
    from app.api.admin_users import router as users_router

    application = create_app(settings)
    paths = {getattr(route, "path", None) for route in application.routes}
    if "/api/admin/users" not in paths:
        application.include_router(users_router)
    if "/api/admin/courses" not in paths:
        application.include_router(content_router)
    return application


def _http(client: TestClient, operation: str, token: str) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if operation == "create":
        return client.post(
            "/api/admin/users",
            headers=headers,
            json={
                "user": {
                    "username": "SyntheticAtomicCreated",
                    "password": secrets.token_urlsafe(12),
                    "roleId": 3,
                }
            },
        )
    if operation == "patch":
        return client.patch(
            "/api/admin/users/6", headers=headers, json={"user": {"realName": "合成HTTP更新"}}
        )
    if operation == "batch":
        return client.patch(
            "/api/admin/users/batch",
            headers=headers,
            json={
                "items": [
                    {"userId": 6, "profile": {"intro": None}},
                    {"userId": 3, "profile": {"level": 7}},
                ]
            },
        )
    if operation == "deactivate":
        return client.delete("/api/admin/users/6", headers=headers)
    if operation == "assign":
        return client.put("/api/admin/users/6/store", headers=headers, json={"storeId": 2})
    if operation == "course":
        return client.patch("/api/admin/courses/1", headers=headers, json={"durationMinutes": 180})
    return client.patch(
        "/api/admin/course-categories/1", headers=headers, json={"description": "合成HTTP分类更新"}
    )


def _schedule(factory: sessionmaker[Session], settings: Settings, payload: dict[str, Any]) -> None:
    with factory() as session:
        create_manager_schedule(
            session, _token(settings), settings, ScheduleCreate.model_validate(payload)
        )


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_admin_writes_acquire_immediate_before_authentication_or_resource_queries(
    settings: Settings, admin_database: SchedulingDatabase, operation: str
) -> None:
    engine, factory = admin_database
    statements: list[str] = []

    def capture(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with factory() as session:
            _call(operation, session, _token(settings, 10), settings)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements[0] == "BEGIN IMMEDIATE"
    assert any(statement.startswith("SELECT sys_user.") for statement in statements[1:])


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_admin_services_reject_already_started_authentication_session_without_writes(
    settings: Settings, admin_database: SchedulingDatabase, operation: str
) -> None:
    _, factory = admin_database
    original = _snapshot(factory)
    with factory() as session:
        assert session.get(User, 10) is not None
        with pytest.raises(TransactionStateError):
            _call(operation, session, _token(settings, 10), settings)
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["create", "batch", "assign", "course"])
@pytest.mark.parametrize("failure", ["before_write", "after_write", "commit"])
def test_admin_multitable_or_snapshot_write_failure_rolls_back_every_change(
    settings: Settings, admin_database: SchedulingDatabase, operation: str, failure: str
) -> None:
    engine, factory = admin_database
    if operation == "course":
        _schedule(factory, settings, _payload())
    original = _snapshot(factory)

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic admin precommit failure")

    def fail_write(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.startswith(("INSERT INTO ", "UPDATE ", "DELETE FROM ")):
            raise RuntimeError("synthetic admin write failure")

    event_name = {
        "before_write": "before_cursor_execute",
        "after_write": "after_cursor_execute",
        "commit": "commit",
    }[failure]
    listener = fail_commit if failure == "commit" else fail_write
    event.listen(engine, event_name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic admin"):
            _call(operation, session, _token(settings, 10), settings)
    finally:
        event.remove(engine, event_name, listener)
    assert _snapshot(factory) == original
    with factory() as session:
        _call(operation, session, _token(settings, 10), settings)


@pytest.mark.parametrize("operation", _OPERATIONS)
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("permission", 403),
        ("role", 403),
        ("disabled", 401),
        ("version", 401),
        ("revoked", 401),
        ("expired", 401),
    ],
)
def test_admin_http_writer_rechecks_database_identity_and_permission_after_initial_guard(
    settings: Settings,
    admin_database: SchedulingDatabase,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    change: str,
    expected: int,
) -> None:
    _, factory = admin_database
    token = _token(settings, 10)
    application = _application(settings)
    expected_state = [_snapshot(factory)]
    code = {
        "create": "admin:users:create",
        "patch": "admin:users:update",
        "batch": "admin:users:update",
        "deactivate": "admin:users:deactivate",
        "assign": "admin:users:assign-store",
        "course": "admin:content:update",
        "category": "admin:content:update",
    }[operation]

    class FutureDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp((datetime.now(UTC) + timedelta(hours=1)).timestamp(), tz)

    def mutate_then_write() -> Iterator[Session]:
        if change == "expired":
            monkeypatch.setattr("jwt.api_jwt.datetime", FutureDatetime)
        else:
            with factory() as session, session.begin():
                admin = session.get(User, 10)
                assert admin is not None
                if change == "permission":
                    permission_id = session.scalar(
                        select(Permission.id).where(Permission.permission_code == code)
                    )
                    assert permission_id is not None
                    session.execute(
                        delete(RolePermission).where(
                            RolePermission.role_id == 1,
                            RolePermission.permission_id == permission_id,
                        )
                    )
                elif change == "role":
                    admin.role_id = 2
                elif change == "disabled":
                    admin.status = 0
                elif change == "version":
                    admin.auth_version += 1
                else:
                    session.add(
                        TokenRevocation(
                            token_hash=token_digest(token),
                            expires_at=datetime.now(UTC) + timedelta(minutes=10),
                        )
                    )
            expected_state[0] = _snapshot(factory)
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_write
    with TestClient(application) as client:
        response = _http(client, operation, token)
    assert response.status_code == response.json()["code"] == expected
    assert _snapshot(factory) == expected_state[0]


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_admin_busy_write_is_bounded_503_and_does_not_retry_or_partially_write(
    settings: Settings, admin_database: SchedulingDatabase, operation: str
) -> None:
    engine, factory = admin_database
    original = _snapshot(factory)
    writer_engine = create_sqlite_engine(settings.database_path)
    writer_factory = create_session_factory(writer_engine)
    attempts: list[str] = []

    def shorten(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA busy_timeout=50")

    def capture(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE":
            attempts.append(statement)

    def writer() -> Iterator[Session]:
        with writer_factory() as session:
            yield session

    event.listen(writer_engine, "connect", shorten)
    event.listen(writer_engine, "before_cursor_execute", capture)
    application = _application(settings)
    application.dependency_overrides[get_write_session] = writer
    try:
        with TestClient(application) as client, engine.connect() as locker:
            locker.execution_options(sqlite_begin_mode="IMMEDIATE")
            holding = locker.begin()
            started = monotonic()
            try:
                response = _http(client, operation, _token(settings, 10))
            finally:
                holding.rollback()
            assert response.status_code == response.json()["code"] == 503
            assert monotonic() - started < 2 and attempts == ["BEGIN IMMEDIATE"]
            assert "locked" not in response.text and "sys_user" not in response.text
            assert _snapshot(factory) == original
            assert _http(client, operation, _token(settings, 10)).status_code == 200
    finally:
        writer_engine.dispose()


@pytest.mark.parametrize("resource", ["coach", "room"])
@pytest.mark.parametrize("cross_midnight", [False, True])
@pytest.mark.parametrize("same_course", [False, True])
def test_duration_extension_checks_other_courses_and_all_same_course_future_rows_atomically(
    settings: Settings,
    admin_database: SchedulingDatabase,
    resource: str,
    cross_midnight: bool,
    same_course: bool,
) -> None:
    _, factory = admin_database
    first = _payload(hour=20 if cross_midnight else 8)
    second = _payload(
        course_id=1 if same_course else 2,
        day=2 if cross_midnight else 1,
        hour=8 if cross_midnight else 10,
        coach_id=2 if resource == "coach" else 3,
        room="合成教室甲" if resource == "room" else "其他合成教室",
    )
    _schedule(factory, settings, first)
    _schedule(factory, settings, second)
    original = _snapshot(factory)
    with factory() as session, pytest.raises(ApiError) as caught:
        update_resource(
            session,
            _token(settings, 10),
            settings,
            "courses",
            1,
            CoursePatch.model_validate(
                {"courseName": "应整体回滚", "durationMinutes": 780 if cross_midnight else 180}
            ),
        )
    assert caught.value.status_code == 409 and _snapshot(factory) == original


@pytest.mark.parametrize("new_duration", [90, None])
def test_duration_change_updates_only_all_future_active_snapshots_in_one_transaction(
    settings: Settings,
    admin_database: SchedulingDatabase,
    monkeypatch: pytest.MonkeyPatch,
    new_duration: int | None,
) -> None:
    _, factory = admin_database
    current = datetime(2035, 1, 1, 10, tzinfo=SHANGHAI)
    monkeypatch.setattr("app.services.schedule_guards.utc_now", lambda: current)
    with factory() as session, session.begin():
        course = session.get(Course, 1)
        assert course is not None
        course.duration_minutes = 60
        for sid, start, status, duration in (
            (1, datetime(2020, 1, 1, 8, tzinfo=SHANGHAI), 1, 45),
            (2, datetime(2035, 1, 1, 8, tzinfo=SHANGHAI), 1, 180),
            (3, current, 1, 60),
            (4, datetime(2035, 1, 1, 14, tzinfo=SHANGHAI), 1, 60),
            (5, datetime(2035, 1, 1, 20, tzinfo=SHANGHAI), 1, 60),
            (6, datetime(2035, 1, 2, 8, tzinfo=SHANGHAI), 0, 150),
        ):
            session.add(
                StoreCourseSchedule(
                    schedule_id=sid,
                    store_id=1,
                    course_id=1,
                    coach_id=None,
                    course_date=start.date(),
                    start_time=start,
                    end_time=start + timedelta(minutes=duration),
                    duration_minutes=duration,
                    classroom_name=None,
                    status=status,
                )
            )
    before = _snapshot(factory)
    with factory() as session:
        update_resource(
            session,
            _token(settings, 10),
            settings,
            "courses",
            1,
            CoursePatch.model_validate({"durationMinutes": new_duration}),
        )
    with factory() as session:
        rows = list(
            session.scalars(select(StoreCourseSchedule).order_by(StoreCourseSchedule.schedule_id))
        )
        effective = 120 if new_duration is None else new_duration
        assert [row.duration_minutes for row in rows] == [45, 180, 60, effective, effective, 150]
        assert all(
            row.end_time - row.start_time == timedelta(minutes=row.duration_minutes) for row in rows
        )
        assert (
            session.scalar(select(Course.duration_minutes).where(Course.course_id == 1))
            == new_duration
        )
    after = _snapshot(factory)
    assert [after["t_store_course_schedule"][index] for index in (0, 1, 2, 5)] == [
        before["t_store_course_schedule"][index] for index in (0, 1, 2, 5)
    ]


@pytest.mark.parametrize(
    "change",
    ["course", "category", "inactive_category", "coach_disable", "coach_role", "coach_transfer"],
)
@pytest.mark.parametrize("cancelled", [False, True])
def test_future_active_schedules_guard_resource_and_coach_changes_but_cancelled_history_does_not(
    settings: Settings, admin_database: SchedulingDatabase, change: str, cancelled: bool
) -> None:
    _, factory = admin_database
    _schedule(factory, settings, _payload(status=0 if cancelled else 1))
    original = _snapshot(factory)

    def write(session: Session) -> None:
        token = _token(settings, 10)
        if change == "course":
            update_resource(
                session, token, settings, "courses", 1, CoursePatch.model_validate({"status": 0})
            )
        elif change == "category":
            update_resource(
                session,
                token,
                settings,
                "course-categories",
                1,
                CourseCategoryPatch.model_validate({"status": 0}),
            )
        elif change == "inactive_category":
            update_resource(
                session,
                token,
                settings,
                "courses",
                1,
                CoursePatch.model_validate({"categoryId": 2}),
            )
        elif change == "coach_disable":
            deactivate_user(session, token, settings, 2)
        elif change == "coach_role":
            patch_user(
                session, token, settings, 2, AdminUserPatch.model_validate({"user": {"roleId": 3}})
            )
        else:
            assign_store(session, token, settings, 2, AssignStore.model_validate({"storeId": 2}))

    if cancelled:
        with factory() as session:
            write(session)
        after = _snapshot(factory)
        assert after["t_store_course_schedule"] == original["t_store_course_schedule"]
        assert after != original
    else:
        with factory() as session, pytest.raises(ApiError) as caught:
            write(session)
        assert caught.value.status_code == 409 and _snapshot(factory) == original


def _compete(engine: Any, jobs: list[Callable[[], Any]]) -> list[int]:
    barrier = Barrier(2)
    connections: set[int] = set()

    def capture(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE":
            connections.add(id(connection.connection.driver_connection))
            barrier.wait(timeout=10)

    def result(job: Callable[[], Any]) -> int:
        try:
            job()
            return 200
        except ApiError as error:
            return error.status_code

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(result, job) for job in jobs]
            outcomes = [future.result(timeout=20) for future in futures]
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(connections) == 2
    return outcomes


@pytest.mark.parametrize(
    "change", ["course", "category", "coach_disable", "coach_role", "coach_transfer"]
)
def test_admin_resource_change_competes_with_manager_create_using_independent_connections(
    settings: Settings, admin_database: SchedulingDatabase, change: str
) -> None:
    engine, factory = admin_database

    def admin() -> None:
        token = _token(settings, 10)
        with factory() as session:
            if change == "course":
                update_resource(
                    session,
                    token,
                    settings,
                    "courses",
                    1,
                    CoursePatch.model_validate({"status": 0}),
                )
            elif change == "category":
                update_resource(
                    session,
                    token,
                    settings,
                    "course-categories",
                    1,
                    CourseCategoryPatch.model_validate({"status": 0}),
                )
            elif change == "coach_disable":
                deactivate_user(session, token, settings, 2)
            elif change == "coach_role":
                patch_user(
                    session,
                    token,
                    settings,
                    2,
                    AdminUserPatch.model_validate({"user": {"roleId": 3}}),
                )
            else:
                assign_store(
                    session, token, settings, 2, AssignStore.model_validate({"storeId": 2})
                )

    def manager() -> None:
        _schedule(factory, settings, _payload())

    outcomes = sorted(_compete(engine, [admin, manager]))
    assert outcomes == [200, 409] or (change == "coach_transfer" and outcomes == [200, 403])
    with factory() as session:
        rows = list(session.scalars(select(StoreCourseSchedule)))
        assert len(rows) <= 1
        if rows:
            assert session.scalar(select(Course.status).where(Course.course_id == 1)) == 1
            assert (
                session.scalar(select(CourseCategory.status).where(CourseCategory.category_id == 1))
                == 1
            )
            coach = session.get(User, 2)
            assert coach is not None and coach.status == 1 and coach.role_id == 4
            assert (
                session.scalar(
                    select(UserStore.store_id)
                    .where(UserStore.user_id == 2)
                    .order_by(UserStore.id.desc())
                    .limit(1)
                )
                == 1
            )


@pytest.mark.parametrize("cross_midnight", [False, True])
def test_duration_extension_and_adjacent_manager_create_cannot_both_commit_conflicting_snapshots(
    settings: Settings, admin_database: SchedulingDatabase, cross_midnight: bool
) -> None:
    engine, factory = admin_database
    if cross_midnight:
        with factory() as session, session.begin():
            course = session.get(Course, 1)
            assert course is not None
            course.duration_minutes = 720
    _schedule(factory, settings, _payload(hour=20 if cross_midnight else 8))

    def admin() -> None:
        with factory() as session:
            update_resource(
                session,
                _token(settings, 10),
                settings,
                "courses",
                1,
                CoursePatch.model_validate({"durationMinutes": 780 if cross_midnight else 180}),
            )

    def manager() -> None:
        _schedule(
            factory,
            settings,
            _payload(course_id=2, day=2 if cross_midnight else 1, hour=8 if cross_midnight else 10),
        )

    assert sorted(_compete(engine, [admin, manager])) == [200, 409]
    with factory() as session:
        rows = list(
            session.scalars(select(StoreCourseSchedule).order_by(StoreCourseSchedule.start_time))
        )
        assert len(rows) in {1, 2}
        if len(rows) == 2:
            assert rows[0].end_time <= rows[1].start_time
        else:
            assert rows[0].duration_minutes == (780 if cross_midnight else 180)


def test_two_admins_cannot_concurrently_demote_the_last_enabled_administrator(
    settings: Settings, admin_database: SchedulingDatabase
) -> None:
    engine, factory = admin_database

    def demote(user_id: int) -> Callable[[], None]:
        def write() -> None:
            with factory() as session:
                patch_user(
                    session,
                    _token(settings, user_id),
                    settings,
                    user_id,
                    AdminUserPatch.model_validate({"user": {"roleId": 3}}),
                )

        return write

    assert sorted(_compete(engine, [demote(10), demote(11)])) == [200, 409]
    with factory() as session:
        enabled = list(
            session.scalars(select(User.user_id).where(User.role_id == 1, User.status == 1))
        )
        assert len(enabled) == 1


def test_concurrent_same_store_assignment_is_idempotent_and_adds_only_one_history_row(
    settings: Settings, admin_database: SchedulingDatabase
) -> None:
    engine, factory = admin_database
    results: list[dict[str, Any]] = []
    with factory() as session:
        before = list(session.scalars(select(UserStore.id).where(UserStore.user_id == 6)))

    def assign() -> None:
        with factory() as session:
            result = assign_store(
                session,
                _token(settings, 10),
                settings,
                6,
                AssignStore.model_validate({"storeId": 2}),
            )
            results.append(result.model_dump(by_alias=True))

    assert _compete(engine, [assign, assign]) == [200, 200]
    assert len(results) == 2 and results[0] == results[1]
    with factory() as session:
        after = list(session.scalars(select(UserStore.id).where(UserStore.user_id == 6)))
        assert len(after) == len(before) + 1
