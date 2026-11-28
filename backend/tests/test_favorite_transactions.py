"""收藏真实文件SQLite的锁内复验、双连接竞争与失败原子性。"""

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
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import (
    Action,
    ActionCategory,
    ActionFavorite,
    Course,
    CourseCategory,
    CourseFavorite,
    Permission,
    RolePermission,
    TokenRevocation,
    User,
)
from app.services.auth import token_digest
from app.services.favorites import set_action_favorite, set_course_favorite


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
def favorite_database(settings: Settings) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session, session.begin():
        session.add_all(
            User(
                user_id=user_id,
                role_id=3,
                username=f"FavoriteWriter{user_id}",
                password="合成不可登录收藏事务夹具",
                status=1,
                auth_version=1,
            )
            for user_id in (1, 2)
        )
        session.add(ActionCategory(category_id=1, category_name="合成动作分类"))
        session.add(CourseCategory(category_id=1, category_name="合成课程分类", status=1))
        session.flush()
        session.add_all(
            [
                Action(action_id=1, action_name="合成动作", category_id=1),
                Course(course_id=1, course_name="合成课程", category_id=1, status=1),
            ]
        )
    yield engine, factory
    engine.dispose()


def _set(
    kind: str,
    session: Session,
    token: str,
    settings: Settings,
    favorited: bool,
    target_id: int = 1,
) -> bool:
    result = (
        set_action_favorite(session, token, settings, target_id, favorited)
        if kind == "action"
        else set_course_favorite(session, token, settings, target_id, favorited)
    )
    assert result.favorited is favorited
    return result.favorited


def _rows(factory: sessionmaker[Session], kind: str) -> list[tuple[int, int, int, datetime]]:
    model = ActionFavorite if kind == "action" else CourseFavorite
    target_column = ActionFavorite.action_id if kind == "action" else CourseFavorite.course_id
    with factory() as session:
        return [
            (row[0], row[1], row[2], row[3])
            for row in session.execute(
                select(model.favorite_id, model.user_id, target_column, model.created_at).order_by(
                    model.favorite_id
                )
            )
        ]


@pytest.mark.parametrize("kind", ["action", "course"])
@pytest.mark.parametrize("favorited", [True, False])
@pytest.mark.parametrize("change", ["permission", "disabled", "version", "revoked", "expired"])
def test_http_favorite_write_rechecks_identity_and_exact_grant_after_initial_guard(
    settings: Settings,
    favorite_database: tuple[Engine, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    favorited: bool,
    change: str,
) -> None:
    _, factory = favorite_database
    token = _token(settings)
    with factory() as session:
        _set(kind, session, token, settings, True)
    original = _rows(factory, kind)
    application = create_app(settings)

    class FutureDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp((datetime.now(UTC) + timedelta(hours=1)).timestamp(), tz)

    def mutate_then_open_write_session() -> Iterator[Session]:
        if change == "expired":
            # 默认守卫已经成功，此后仅推进JWT校验时钟，不能依赖初验缓存。
            monkeypatch.setattr("jwt.api_jwt.datetime", FutureDatetime)
        else:
            with factory() as mutator, mutator.begin():
                user = mutator.get(User, 1)
                assert user is not None
                if change == "permission":
                    permission_id = mutator.scalar(
                        select(Permission.id).where(
                            Permission.permission_code == "profile:favorite:write"
                        )
                    )
                    mutator.execute(
                        delete(RolePermission).where(
                            RolePermission.role_id == 3,
                            RolePermission.permission_id == permission_id,
                        )
                    )
                elif change == "disabled":
                    user.status = 0
                elif change == "version":
                    user.auth_version += 1
                else:
                    mutator.add(
                        TokenRevocation(
                            token_hash=token_digest(token),
                            expires_at=datetime.now(UTC) + timedelta(minutes=10),
                        )
                    )
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_open_write_session
    with TestClient(application) as client:
        response = client.request(
            "PUT" if favorited else "DELETE",
            f"/api/me/{kind}-favorites/1",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert (
        response.status_code == response.json()["code"] == (403 if change == "permission" else 401)
    )
    assert _rows(factory, kind) == original


@pytest.mark.parametrize("change", ["course", "category", "deleted"])
def test_course_target_is_revalidated_after_guard_on_an_independent_connection(
    settings: Settings,
    favorite_database: tuple[Engine, sessionmaker[Session]],
    change: str,
) -> None:
    _, factory = favorite_database
    application = create_app(settings)

    def change_target_then_open_write_session() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            if change == "deleted":
                mutator.execute(delete(Course).where(Course.course_id == 1))
            elif change == "course":
                target = mutator.get(Course, 1)
                assert target is not None
                target.status = 0
            else:
                category = mutator.get(CourseCategory, 1)
                assert category is not None
                category.status = 0
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = change_target_then_open_write_session
    with TestClient(application) as client:
        response = client.put(
            "/api/me/course-favorites/1",
            headers={"Authorization": f"Bearer {_token(settings)}"},
        )
    assert response.status_code == response.json()["code"] == (404 if change == "deleted" else 409)
    assert _rows(factory, "course") == []


@pytest.mark.parametrize("kind", ["action", "course"])
def test_first_sql_is_immediate_and_repeated_put_preserves_identity_and_creation_time(
    settings: Settings, favorite_database: tuple[Engine, sessionmaker[Session]], kind: str
) -> None:
    engine, factory = favorite_database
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

    token = _token(settings)
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with factory() as session:
            _set(kind, session, token, settings, True)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements[0] == "BEGIN IMMEDIATE"
    assert any(statement.startswith("SELECT sys_user.") for statement in statements[1:])
    before = _rows(factory, kind)
    assert len(before) == 1 and before[0][3].tzinfo is not None
    with factory() as session:
        _set(kind, session, token, settings, True)
    assert _rows(factory, kind) == before


@pytest.mark.parametrize("kind", ["action", "course"])
@pytest.mark.parametrize("favorited", [True, False])
@pytest.mark.parametrize("failure", ["sql", "commit"])
def test_write_or_commit_failure_rolls_back_the_whole_favorite_change(
    settings: Settings,
    favorite_database: tuple[Engine, sessionmaker[Session]],
    kind: str,
    favorited: bool,
    failure: str,
) -> None:
    engine, factory = favorite_database
    token = _token(settings)
    if not favorited:
        with factory() as session:
            _set(kind, session, token, settings, True)
    original = _rows(factory, kind)

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic favorite commit failure")

    def fail_sql(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        verb = "INSERT" if favorited else "DELETE"
        if statement.startswith(verb) and f"y_user_{kind}_favorite" in statement:
            raise RuntimeError("synthetic favorite SQL failure")

    listener = fail_commit if failure == "commit" else fail_sql
    event_name = "commit" if failure == "commit" else "before_cursor_execute"
    event.listen(engine, event_name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic favorite"):
            _set(kind, session, token, settings, favorited)
    finally:
        event.remove(engine, event_name, listener)
    assert _rows(factory, kind) == original
    # 回滚没有吊销Token或遗留失败Session状态，新事务可正常完成期望状态。
    with factory() as session:
        _set(kind, session, token, settings, favorited)
    assert len(_rows(factory, kind)) == int(favorited)


@pytest.mark.parametrize("kind", ["action", "course"])
def test_two_independent_connections_concurrent_put_create_exactly_one_relation(
    settings: Settings, favorite_database: tuple[Engine, sessionmaker[Session]], kind: str
) -> None:
    _, factory = favorite_database
    barrier = Barrier(2)
    token = _token(settings)

    def put() -> bool:
        with factory() as session:
            barrier.wait(timeout=10)
            return _set(kind, session, token, settings, True)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: put(), range(2)))
    assert results == [True, True]
    original = _rows(factory, kind)
    assert len(original) == 1 and original[0][1:3] == (1, 1)
    with factory() as session:
        _set(kind, session, token, settings, True)
    assert _rows(factory, kind) == original


@pytest.mark.parametrize("kind", ["action", "course"])
def test_concurrent_repeated_delete_does_not_remove_another_users_relation(
    settings: Settings, favorite_database: tuple[Engine, sessionmaker[Session]], kind: str
) -> None:
    _, factory = favorite_database
    for user_id in (1, 2):
        with factory() as session:
            _set(kind, session, _token(settings, user_id), settings, True)
    other = next(row for row in _rows(factory, kind) if row[1] == 2)
    barrier = Barrier(2)
    token = _token(settings)

    def remove() -> bool:
        with factory() as session:
            barrier.wait(timeout=10)
            return _set(kind, session, token, settings, False)

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(lambda _: remove(), range(2))) == [False, False]
    assert _rows(factory, kind) == [other]
    with factory() as session:
        _set(kind, session, token, settings, False, target_id=2**63 - 1)
    assert _rows(factory, kind) == [other]


@pytest.mark.parametrize("kind", ["action", "course"])
@pytest.mark.parametrize("first_state", [True, False])
def test_opposite_writes_wait_for_the_first_connection_and_finish_in_serial_order(
    settings: Settings,
    favorite_database: tuple[Engine, sessionmaker[Session]],
    kind: str,
    first_state: bool,
) -> None:
    engine, factory = favorite_database
    token = _token(settings)
    if not first_state:
        with factory() as session:
            _set(kind, session, token, settings, True)
    first_writing = Event()
    allow_commit = Event()
    second_attempted = Event()

    def pause_first_before_commit(connection: Any) -> None:
        if not first_writing.is_set():
            first_writing.set()
            assert allow_commit.wait(timeout=10)

    def capture_second_attempt(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE" and first_writing.is_set():
            second_attempted.set()

    def write(state: bool) -> bool:
        with factory() as session:
            return _set(kind, session, token, settings, state)

    event.listen(engine, "commit", pause_first_before_commit)
    event.listen(engine, "before_cursor_execute", capture_second_attempt)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(write, first_state)
            assert first_writing.wait(timeout=10)
            second = executor.submit(write, not first_state)
            try:
                assert second_attempted.wait(timeout=10)
                assert not second.done()
            finally:
                allow_commit.set()
            assert first.result(timeout=10) is first_state
            assert second.result(timeout=10) is not first_state
    finally:
        allow_commit.set()
        event.remove(engine, "commit", pause_first_before_commit)
        event.remove(engine, "before_cursor_execute", capture_second_attempt)
    assert len(_rows(factory, kind)) == int(not first_state)


@pytest.mark.parametrize("kind", ["action", "course"])
def test_busy_write_has_one_bounded_attempt_returns_503_and_leaves_no_partial_relation(
    settings: Settings, favorite_database: tuple[Engine, sessionmaker[Session]], kind: str
) -> None:
    engine, factory = favorite_database
    write_engine = create_sqlite_engine(settings.database_path)
    write_factory = create_session_factory(write_engine)
    attempts: list[str] = []

    def short_busy_timeout(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA busy_timeout=50")

    def count_attempt(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE":
            attempts.append(statement)

    event.listen(write_engine, "connect", short_busy_timeout)
    event.listen(write_engine, "before_cursor_execute", count_attempt)
    application = create_app(settings)

    def use_write_engine() -> Iterator[Session]:
        with write_factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = use_write_engine
    try:
        with TestClient(application) as client, engine.connect() as locker:
            locker.execution_options(sqlite_begin_mode="IMMEDIATE")
            holding = locker.begin()
            started = monotonic()
            try:
                response = client.put(
                    f"/api/me/{kind}-favorites/1",
                    headers={"Authorization": f"Bearer {_token(settings)}"},
                )
            finally:
                holding.rollback()
            assert response.status_code == response.json()["code"] == 503
            assert monotonic() - started < 2
            assert attempts == ["BEGIN IMMEDIATE"]
            assert "locked" not in response.text and "y_user_" not in response.text
            assert _rows(factory, kind) == []
            response = client.put(
                f"/api/me/{kind}-favorites/1",
                headers={"Authorization": f"Bearer {_token(settings)}"},
            )
            assert response.status_code == 200
            assert len(_rows(factory, kind)) == 1
    finally:
        write_engine.dispose()


@pytest.mark.parametrize("kind", ["action", "course"])
def test_service_rejects_a_session_that_already_started_authentication_reads(
    settings: Settings, favorite_database: tuple[Engine, sessionmaker[Session]], kind: str
) -> None:
    from app.core.transactions import TransactionStateError

    _, factory = favorite_database
    with factory() as session:
        assert session.get(User, 1) is not None
        with pytest.raises(TransactionStateError):
            _set(kind, session, _token(settings), settings, True)
    assert _rows(factory, kind) == []
