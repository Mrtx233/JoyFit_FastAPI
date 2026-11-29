"""正式文件 SQLite 的排课串行写、锁内复验和原子回滚验收。"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from time import monotonic
from typing import Any, Self
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.transactions import TransactionStateError, transaction
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import (
    Course,
    CourseCategory,
    Permission,
    Province,
    RolePermission,
    Store,
    StoreCourseSchedule,
    TokenRevocation,
    User,
    UserStore,
)
from app.schemas.scheduling import ScheduleCreate, SchedulePatch
from app.services.auth import token_digest
from app.services.scheduling import (
    create_manager_schedule,
    delete_manager_schedule,
    patch_manager_schedule,
)

type SchedulingDatabase = tuple[Engine, sessionmaker[Session]]


def _token(settings: Settings, user_id: int = 1) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "authVersion": 1,
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


@pytest.fixture
def scheduling_database(settings: Settings) -> Iterator[SchedulingDatabase]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session, session.begin():
        session.add(Province(province_id=1, province_name="合成排课省"))
        session.add_all(
            User(
                user_id=user_id,
                role_id=role_id,
                username=f"ScheduleTransaction{user_id}",
                password="合成不可登录排课事务夹具",
                status=1,
                auth_version=1,
            )
            for user_id, role_id in ((1, 2), (2, 4), (3, 4), (4, 2), (5, 4), (6, 3))
        )
        session.add(CourseCategory(category_id=1, category_name="合成排课分类", status=1))
        session.flush()
        session.add_all(
            Store(
                store_id=store_id,
                store_name=f"合成排课门店{store_id}",
                store_type=1,
                province_id=1,
            )
            for store_id in (1, 2)
        )
        session.add_all(
            Course(
                course_id=course_id,
                course_name=f"合成排课课程{course_id}",
                category_id=1,
                duration_minutes=duration,
                status=1,
            )
            for course_id, duration in ((1, 120), (2, 90), (3, 780), (4, None))
        )
        session.flush()
        session.add_all(
            UserStore(user_id=user_id, role_id=role_id, store_id=store_id)
            for user_id, role_id, store_id in (
                (1, 2, 1),
                (2, 4, 1),
                (3, 4, 1),
                (4, 2, 2),
                (5, 4, 2),
                (6, 3, 1),
            )
        )
    yield engine, factory
    engine.dispose()


def _payload(
    *,
    course_id: int = 1,
    day: int = 1,
    hour: int = 8,
    coach_id: int | None = 2,
    room: str | None = "合成教室甲",
    status: int = 1,
) -> dict[str, Any]:
    return {
        "courseId": course_id,
        "courseDate": f"2035-01-{day:02}",
        "startTime": f"2035-01-{day:02}T{hour:02}:00:00+08:00",
        "coachId": coach_id,
        "classroomName": room,
        "status": status,
    }


def _snapshot(factory: sessionmaker[Session]) -> list[Any]:
    with factory() as session:
        return list(
            session.execute(
                select(
                    StoreCourseSchedule.schedule_id,
                    StoreCourseSchedule.store_id,
                    StoreCourseSchedule.course_id,
                    StoreCourseSchedule.coach_id,
                    StoreCourseSchedule.course_date,
                    StoreCourseSchedule.start_time,
                    StoreCourseSchedule.end_time,
                    StoreCourseSchedule.duration_minutes,
                    StoreCourseSchedule.classroom_name,
                    StoreCourseSchedule.status,
                    StoreCourseSchedule.created_at,
                    StoreCourseSchedule.updated_at,
                ).order_by(StoreCourseSchedule.schedule_id)
            )
        )


def _seed_schedule(factory: sessionmaker[Session], settings: Settings) -> None:
    with factory() as session:
        create_manager_schedule(
            session, _token(settings), settings, ScheduleCreate.model_validate(_payload())
        )


def _call(operation: str, session: Session, token: str, settings: Settings) -> None:
    if operation == "create":
        create_manager_schedule(session, token, settings, ScheduleCreate.model_validate(_payload()))
    elif operation == "patch":
        patch_manager_schedule(
            session,
            token,
            settings,
            1,
            SchedulePatch.model_validate({"classroomName": "合成更新教室"}),
        )
    else:
        delete_manager_schedule(session, token, settings, 1)


def _http(client: TestClient, operation: str, token: str) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    path = "/api/manager/store-course-schedules"
    if operation == "create":
        return client.post(path, headers=headers, json=_payload())
    if operation == "patch":
        return client.patch(path + "/1", headers=headers, json={"classroomName": "更新教室"})
    return client.delete(path + "/1", headers=headers)


@pytest.mark.parametrize("operation", ["create", "patch", "delete"])
def test_schedule_write_acquires_immediate_before_any_auth_or_resource_query(
    settings: Settings, scheduling_database: SchedulingDatabase, operation: str
) -> None:
    engine, factory = scheduling_database
    if operation != "create":
        _seed_schedule(factory, settings)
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
            _call(operation, session, _token(settings), settings)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements[0] == "BEGIN IMMEDIATE"
    assert any(sql.startswith("SELECT sys_user.") for sql in statements[1:])
    assert any("y_user_store" in sql for sql in statements[1:])


@pytest.mark.parametrize("operation", ["create", "patch", "delete"])
def test_schedule_service_rejects_preexisting_auth_transaction_without_writing(
    settings: Settings, scheduling_database: SchedulingDatabase, operation: str
) -> None:
    _, factory = scheduling_database
    if operation != "create":
        _seed_schedule(factory, settings)
    original = _snapshot(factory)
    with factory() as session:
        assert session.get(User, 1) is not None
        with pytest.raises(TransactionStateError):
            _call(operation, session, _token(settings), settings)
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["create", "patch", "delete"])
@pytest.mark.parametrize("failure", ["sql", "after_write", "commit"])
def test_schedule_sql_and_precommit_failure_roll_back_entire_operation(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
    operation: str,
    failure: str,
) -> None:
    engine, factory = scheduling_database
    if operation != "create":
        _seed_schedule(factory, settings)
    original = _snapshot(factory)
    prefix = {"create": "INSERT INTO", "patch": "UPDATE", "delete": "DELETE FROM"}[operation]

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic scheduling precommit failure")

    def fail_sql(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.startswith(prefix + " t_store_course_schedule"):
            raise RuntimeError("synthetic scheduling SQL failure")

    name = {
        "sql": "before_cursor_execute",
        "after_write": "after_cursor_execute",
        "commit": "commit",
    }[failure]
    listener = fail_commit if failure == "commit" else fail_sql
    event.listen(engine, name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic scheduling"):
            _call(operation, session, _token(settings), settings)
    finally:
        event.remove(engine, name, listener)
    assert _snapshot(factory) == original
    with factory() as session:
        _call(operation, session, _token(settings), settings)


@pytest.mark.parametrize("resource", ["coach", "room", "same_course_start"])
@pytest.mark.parametrize("cross_midnight", [False, True])
def test_two_independent_connections_competing_to_create_allow_exactly_one_schedule(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
    resource: str,
    cross_midnight: bool,
) -> None:
    engine, factory = scheduling_database
    first = _payload(course_id=3 if cross_midnight else 1, hour=20 if cross_midnight else 8)
    second = _payload(
        course_id=2,
        day=2 if cross_midnight else 1,
        coach_id=2 if resource == "coach" else 3,
        room="合成教室甲" if resource == "room" else "合成教室乙",
    )
    if resource == "same_course_start":
        second.update({name: first[name] for name in ("courseId", "courseDate", "startTime")})
    gate = Barrier(2)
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
            gate.wait(timeout=10)

    def write(payload: dict[str, Any]) -> int:
        try:
            with factory() as session:
                create_manager_schedule(
                    session, _token(settings), settings, ScheduleCreate.model_validate(payload)
                )
            return 200
        except ApiError as error:
            return error.status_code

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            jobs = [executor.submit(write, payload) for payload in (first, second)]
            assert sorted(job.result(timeout=15) for job in jobs) == [200, 409]
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(connections) == 2
    assert len(_snapshot(factory)) == 1


@pytest.mark.parametrize("cross_midnight", [False, True])
def test_same_coach_conflict_is_global_even_when_current_store_has_changed(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
    cross_midnight: bool,
) -> None:
    _, factory = scheduling_database
    with factory() as session:
        create_manager_schedule(
            session,
            _token(settings),
            settings,
            ScheduleCreate.model_validate(
                _payload(course_id=3 if cross_midnight else 1, hour=20 if cross_midnight else 8)
            ),
        )
    with factory() as session, session.begin():
        session.add(UserStore(user_id=2, role_id=4, store_id=2))
    original = _snapshot(factory)
    with factory() as session, pytest.raises(ApiError) as caught:
        create_manager_schedule(
            session,
            _token(settings, 4),
            settings,
            ScheduleCreate.model_validate(
                _payload(course_id=2, day=2 if cross_midnight else 1, room="另一门店教室")
            ),
        )
    assert caught.value.status_code == 409
    assert _snapshot(factory) == original


def test_adjacent_intervals_and_empty_room_do_not_introduce_false_conflicts(
    settings: Settings, scheduling_database: SchedulingDatabase
) -> None:
    _, factory = scheduling_database
    with factory() as session:
        create_manager_schedule(
            session, _token(settings), settings, ScheduleCreate.model_validate(_payload())
        )
    for payload in (
        _payload(course_id=2, hour=10),
        _payload(course_id=1, hour=14, coach_id=None, room=None),
        _payload(course_id=2, hour=14, coach_id=None, room=None),
    ):
        with factory() as session:
            create_manager_schedule(
                session, _token(settings), settings, ScheduleCreate.model_validate(payload)
            )
    assert len(_snapshot(factory)) == 4


def test_adjacent_cross_midnight_intervals_can_share_both_coach_and_room(
    settings: Settings, scheduling_database: SchedulingDatabase
) -> None:
    _, factory = scheduling_database
    with factory() as session, session.begin():
        course = session.get(Course, 3)
        assert course is not None
        course.duration_minutes = 720
    for payload in (_payload(course_id=3, hour=20), _payload(course_id=2, day=2, hour=8)):
        with factory() as session:
            create_manager_schedule(
                session, _token(settings), settings, ScheduleCreate.model_validate(payload)
            )
    first, second = _snapshot(factory)
    assert first.end_time == second.start_time
    assert first.course_date != second.course_date


@pytest.mark.parametrize("resource", ["coach", "room", "same_course_start"])
def test_reactivating_cancelled_schedule_checks_conflicts_and_preserves_cancelled_row(
    settings: Settings, scheduling_database: SchedulingDatabase, resource: str
) -> None:
    _, factory = scheduling_database
    with factory() as session:
        create_manager_schedule(
            session,
            _token(settings),
            settings,
            ScheduleCreate.model_validate(_payload(status=0)),
        )
    with factory() as session:
        create_manager_schedule(
            session,
            _token(settings),
            settings,
            ScheduleCreate.model_validate(
                _payload(
                    course_id=1 if resource == "same_course_start" else 2,
                    coach_id=2 if resource == "coach" else 3,
                    room="合成教室甲" if resource == "room" else "合成教室乙",
                )
            ),
        )
    original = _snapshot(factory)
    with factory() as session, pytest.raises(ApiError) as caught:
        patch_manager_schedule(
            session, _token(settings), settings, 1, SchedulePatch.model_validate({"status": 1})
        )
    assert caught.value.status_code == 409
    assert _snapshot(factory) == original


def test_patch_excludes_itself_and_conflicting_patch_rolls_back_every_field(
    settings: Settings, scheduling_database: SchedulingDatabase
) -> None:
    _, factory = scheduling_database
    _seed_schedule(factory, settings)
    with factory() as session:
        patch_manager_schedule(
            session, _token(settings), settings, 1, SchedulePatch.model_validate(_payload())
        )
    with factory() as session:
        create_manager_schedule(
            session,
            _token(settings),
            settings,
            ScheduleCreate.model_validate(
                _payload(course_id=2, hour=14, coach_id=3, room="教室乙")
            ),
        )
    original = _snapshot(factory)
    with factory() as session, pytest.raises(ApiError) as caught:
        patch_manager_schedule(
            session,
            _token(settings),
            settings,
            2,
            SchedulePatch.model_validate(
                {"startTime": "2035-01-01T08:00:00+08:00", "coachId": 2, "classroomName": "更名"}
            ),
        )
    assert caught.value.status_code == 409
    assert _snapshot(factory) == original


@pytest.mark.parametrize("release", ["cancel", "delete"])
def test_waiting_create_uses_cancellation_or_deletion_committed_by_other_connection(
    settings: Settings, scheduling_database: SchedulingDatabase, release: str
) -> None:
    engine, factory = scheduling_database
    _seed_schedule(factory, settings)
    first_ready, allow_commit, second_attempted = Event(), Event(), Event()
    connections: set[int] = set()

    def pause_first(connection: Any) -> None:
        if not first_ready.is_set():
            first_ready.set()
            assert allow_commit.wait(timeout=10)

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
            if first_ready.is_set():
                second_attempted.set()

    def release_first() -> None:
        with factory() as session:
            if release == "delete":
                delete_manager_schedule(session, _token(settings), settings, 1)
            else:
                patch_manager_schedule(
                    session,
                    _token(settings),
                    settings,
                    1,
                    SchedulePatch.model_validate({"status": 0}),
                )

    def create_second() -> None:
        with factory() as session:
            create_manager_schedule(
                session, _token(settings), settings, ScheduleCreate.model_validate(_payload())
            )

    event.listen(engine, "commit", pause_first)
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(release_first)
            assert first_ready.wait(timeout=10)
            second = executor.submit(create_second)
            try:
                assert second_attempted.wait(timeout=10) and not second.done()
            finally:
                allow_commit.set()
            first.result(timeout=10)
            second.result(timeout=10)
    finally:
        allow_commit.set()
        event.remove(engine, "commit", pause_first)
        event.remove(engine, "before_cursor_execute", capture)
    assert len(connections) == 2
    rows = _snapshot(factory)
    assert len(rows) == (1 if release == "delete" else 2)
    assert sum(row.status for row in rows) == 1


@pytest.mark.parametrize("operation", ["create", "patch", "delete"])
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("permission", 403),
        ("role", 403),
        ("disabled", 401),
        ("version", 401),
        ("revoked", 401),
        ("expired", 401),
        ("manager_null", 403),
        ("manager_transfer", 403),
    ],
)
def test_schedule_write_rechecks_identity_and_current_store_after_initial_http_guard(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    change: str,
    expected: int,
) -> None:
    _, factory = scheduling_database
    if operation != "create":
        _seed_schedule(factory, settings)
    token = _token(settings)
    original = _snapshot(factory)
    application = create_app(settings)

    class FutureDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp((datetime.now(UTC) + timedelta(hours=1)).timestamp(), tz)

    def mutate_then_write() -> Iterator[Session]:
        if change == "expired":
            monkeypatch.setattr("jwt.api_jwt.datetime", FutureDatetime)
        else:
            with factory() as mutator, mutator.begin():
                manager = mutator.get(User, 1)
                assert manager is not None
                if change == "permission":
                    suffix = "update" if operation == "patch" else operation
                    permission_id = mutator.scalar(
                        select(Permission.id).where(
                            Permission.permission_code == f"manager:schedule:{suffix}"
                        )
                    )
                    assert permission_id is not None
                    mutator.execute(
                        delete(RolePermission).where(
                            RolePermission.role_id == 2,
                            RolePermission.permission_id == permission_id,
                        )
                    )
                elif change == "role":
                    manager.role_id = 1
                elif change == "disabled":
                    manager.status = 0
                elif change == "version":
                    manager.auth_version += 1
                elif change == "revoked":
                    mutator.add(
                        TokenRevocation(
                            token_hash=token_digest(token),
                            expires_at=datetime.now(UTC) + timedelta(minutes=10),
                        )
                    )
                else:
                    mutator.add(
                        UserStore(
                            user_id=1,
                            role_id=2,
                            store_id=None if change == "manager_null" else 2,
                        )
                    )
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_write
    with TestClient(application) as client:
        response = _http(client, operation, token)
    assert response.status_code == response.json()["code"] == expected
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["create", "patch"])
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("coach_transfer", 403),
        ("coach_null", 403),
        ("coach_disabled", 409),
        ("coach_role", 409),
        ("course_disabled", 409),
        ("category_disabled", 409),
    ],
)
def test_waiting_schedule_writer_reloads_coach_and_resource_state_after_lock_acquisition(
    settings: Settings,
    scheduling_database: SchedulingDatabase,
    operation: str,
    change: str,
    expected: int,
) -> None:
    engine, factory = scheduling_database
    if operation == "patch":
        _seed_schedule(factory, settings)
    original = _snapshot(factory)
    attempted = Event()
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
            if len(connections) == 2:
                attempted.set()

    def write() -> int:
        try:
            with factory() as session:
                _call(operation, session, _token(settings), settings)
            return 200
        except ApiError as error:
            return error.status_code

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            with factory() as mutator, transaction(mutator, immediate=True):
                if change.startswith("coach_"):
                    coach = mutator.get(User, 2)
                    assert coach is not None
                    if change == "coach_disabled":
                        coach.status = 0
                    elif change == "coach_role":
                        coach.role_id = 3
                    else:
                        mutator.add(
                            UserStore(
                                user_id=2,
                                role_id=4,
                                store_id=None if change == "coach_null" else 2,
                            )
                        )
                elif change == "course_disabled":
                    course = mutator.get(Course, 1)
                    assert course is not None
                    course.status = 0
                else:
                    category = mutator.get(CourseCategory, 1)
                    assert category is not None
                    category.status = 0
                mutator.flush()
                job = executor.submit(write)
                assert attempted.wait(timeout=10) and not job.done()
            assert job.result(timeout=10) == expected
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(connections) == 2
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["create", "patch", "delete"])
def test_busy_schedule_write_returns_bounded_503_with_one_begin_and_no_partial_change(
    settings: Settings, scheduling_database: SchedulingDatabase, operation: str
) -> None:
    engine, factory = scheduling_database
    if operation != "create":
        _seed_schedule(factory, settings)
    original = _snapshot(factory)
    write_engine = create_sqlite_engine(settings.database_path)
    write_factory = create_session_factory(write_engine)
    attempts: list[str] = []

    def shorten_timeout(connection: Any, record: Any) -> None:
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

    def own_writer() -> Iterator[Session]:
        with write_factory() as session:
            yield session

    event.listen(write_engine, "connect", shorten_timeout)
    event.listen(write_engine, "before_cursor_execute", capture)
    application = create_app(settings)
    application.dependency_overrides[get_write_session] = own_writer
    try:
        with TestClient(application) as client, engine.connect() as locker:
            locker.execution_options(sqlite_begin_mode="IMMEDIATE")
            holding = locker.begin()
            started = monotonic()
            try:
                response = _http(client, operation, _token(settings))
            finally:
                holding.rollback()
            assert response.status_code == response.json()["code"] == 503
            assert monotonic() - started < 2
            assert attempts == ["BEGIN IMMEDIATE"]
            assert "locked" not in response.text and "t_store_course_schedule" not in response.text
            assert _snapshot(factory) == original
            assert _http(client, operation, _token(settings)).status_code == 200
    finally:
        write_engine.dispose()
