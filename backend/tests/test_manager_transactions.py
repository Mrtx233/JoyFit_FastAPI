"""店长写业务在正式文件SQLite上的锁内复验、回滚与独立连接竞争。"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from time import monotonic
from typing import Any, Self
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.transactions import TransactionStateError
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import (
    Permission,
    Province,
    RolePermission,
    Store,
    TokenRevocation,
    User,
    UserProfile,
    UserStore,
)
from app.schemas.manager import MembershipUpdate, StorePatch
from app.services.auth import token_digest
from app.services.manager import update_membership, update_store


def _token(settings: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": "1",
            "userId": 1,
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
def manager_database(settings: Settings) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session, session.begin():
        session.add(Province(province_id=1, province_name="合成省"))
        session.add_all(
            User(
                user_id=user_id,
                role_id=role_id,
                username=f"ManagerTransaction{user_id}",
                password="合成不可登录事务夹具",
                status=1,
                auth_version=1,
            )
            for user_id, role_id in ((1, 2), (2, 3), (3, 2), (4, 4))
        )
        session.flush()
        session.add_all(
            Store(
                store_id=store_id,
                store_name=f"合成门店{store_id}",
                store_type=1,
                province_id=1,
                city="原合成城市",
            )
            for store_id in (1, 2)
        )
        session.flush()
        session.add_all(
            UserStore(user_id=user_id, role_id=role_id, store_id=store_id)
            for user_id, role_id, store_id in ((1, 2, 1), (2, 3, 1), (3, 2, 2), (4, 4, 1))
        )
    yield engine, factory
    engine.dispose()


def _snapshot(factory: sessionmaker[Session]) -> tuple[list[Any], list[Any]]:
    with factory() as session:
        stores = list(
            session.execute(
                select(Store.store_id, Store.city, Store.address).order_by(Store.store_id)
            )
        )
        profiles = list(
            session.execute(
                select(
                    UserProfile.user_id,
                    UserProfile.join_time,
                    UserProfile.expire_date,
                    UserProfile.create_time,
                ).order_by(UserProfile.user_id)
            )
        )
    return stores, profiles


def _call(
    operation: str, session: Session, token: str, settings: Settings, revision: int = 1
) -> Any:
    if operation == "store":
        return update_store(
            session, token, settings, StorePatch.model_validate({"city": f"合成城市{revision}"})
        )
    return update_membership(
        session,
        token,
        settings,
        2,
        MembershipUpdate.model_validate(
            {
                "joinTime": f"2026-11-0{revision}T08:10:11+08:00",
                "expireDate": f"2027-11-0{revision}",
            }
        ),
    )


def _http(client: TestClient, operation: str, token: str) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if operation == "store":
        return client.patch("/api/manager/store", headers=headers, json={"city": "写入时当前店"})
    return client.put(
        "/api/manager/members/2/membership",
        headers=headers,
        json={"joinTime": "2026-11-01T08:10:11+08:00", "expireDate": "2027-11-01"},
    )


@pytest.mark.parametrize("operation", ["store", "membership"])
@pytest.mark.parametrize(
    "change", ["permission", "role", "disabled", "version", "revoked", "expired"]
)
def test_manager_write_rechecks_identity_role_and_exact_permission_after_initial_guard(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    change: str,
) -> None:
    _, factory = manager_database
    original = _snapshot(factory)
    token = _token(settings)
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
                user = mutator.get(User, 1)
                assert user is not None
                if change == "permission":
                    code = (
                        "manager:store:update"
                        if operation == "store"
                        else "manager:membership:update"
                    )
                    permission_id = mutator.scalar(
                        select(Permission.id).where(Permission.permission_code == code)
                    )
                    mutator.execute(
                        delete(RolePermission).where(
                            RolePermission.role_id == 2,
                            RolePermission.permission_id == permission_id,
                        )
                    )
                elif change == "role":
                    user.role_id = 1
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

    application.dependency_overrides[get_write_session] = mutate_then_write
    with TestClient(application) as client:
        response = _http(client, operation, token)
    assert (
        response.status_code
        == response.json()["code"]
        == (403 if change in {"permission", "role"} else 401)
    )
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["store", "membership"])
def test_latest_manager_null_relation_after_guard_revokes_store_write(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    _, factory = manager_database
    original = _snapshot(factory)
    application = create_app(settings)

    def unbind_then_write() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            mutator.add(UserStore(user_id=1, role_id=2, store_id=None))
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = unbind_then_write
    with TestClient(application) as client:
        response = _http(client, operation, _token(settings))
    assert response.status_code == response.json()["code"] == 403
    assert _snapshot(factory) == original


def test_store_patch_uses_new_current_store_after_manager_transfer(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = manager_database
    application = create_app(settings)

    def transfer_then_write() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            mutator.add(UserStore(user_id=1, role_id=2, store_id=2))
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = transfer_then_write
    with TestClient(application) as client:
        response = _http(client, "store", _token(settings))
    assert response.status_code == 200 and response.json()["data"]["storeId"] == 2
    with factory() as session:
        first, second = session.get(Store, 1), session.get(Store, 2)
        assert first is not None and first.city == "原合成城市"
        assert second is not None and second.city == "写入时当前店"


@pytest.mark.parametrize(
    "change", ["manager_transfer", "member_transfer", "member_null", "member_role"]
)
def test_membership_rechecks_both_current_relations_and_target_role_inside_lock(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    change: str,
) -> None:
    _, factory = manager_database
    original = _snapshot(factory)
    application = create_app(settings)

    def transfer_then_write() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            if change == "member_role":
                member = mutator.get(User, 2)
                assert member is not None
                member.role_id = 4
            else:
                mutator.add(
                    UserStore(
                        user_id=1 if change == "manager_transfer" else 2,
                        role_id=2 if change == "manager_transfer" else 3,
                        store_id=None if change == "member_null" else 2,
                    )
                )
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = transfer_then_write
    with TestClient(application) as client:
        response = _http(client, "membership", _token(settings))
    assert response.status_code == response.json()["code"] == 403
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["store", "membership"])
def test_manager_write_acquires_immediate_before_any_auth_or_store_query(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    engine, factory = manager_database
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


@pytest.mark.parametrize("operation", ["store", "membership"])
@pytest.mark.parametrize("failure", ["sql", "after_write", "commit"])
def test_manager_store_and_new_profile_writes_roll_back_on_sql_or_precommit_failure(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
    failure: str,
) -> None:
    engine, factory = manager_database
    original = _snapshot(factory)

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic manager precommit failure")

    def fail_sql(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.startswith(
            "UPDATE t_store" if operation == "store" else "INSERT INTO sys_user_profile"
        ):
            raise RuntimeError("synthetic manager SQL failure")

    name = {
        "sql": "before_cursor_execute",
        "after_write": "after_cursor_execute",
        "commit": "commit",
    }[failure]
    listener = fail_commit if failure == "commit" else fail_sql
    event.listen(engine, name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic manager"):
            _call(operation, session, _token(settings), settings)
    finally:
        event.remove(engine, name, listener)
    assert _snapshot(factory) == original
    with factory() as session:
        _call(operation, session, _token(settings), settings)


@pytest.mark.parametrize("operation", ["store", "membership"])
def test_independent_manager_connections_serialize_updates_and_create_only_one_profile(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    engine, factory = manager_database
    token = _token(settings)
    first_ready, allow_commit, second_attempted = Event(), Event(), Event()

    def pause_first(connection: Any) -> None:
        if not first_ready.is_set():
            first_ready.set()
            assert allow_commit.wait(timeout=10)

    def capture_second(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE" and first_ready.is_set():
            second_attempted.set()

    def write(revision: int) -> None:
        with factory() as session:
            _call(operation, session, token, settings, revision)

    event.listen(engine, "commit", pause_first)
    event.listen(engine, "before_cursor_execute", capture_second)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(write, 1)
            assert first_ready.wait(timeout=10)
            second = executor.submit(write, 2)
            try:
                assert second_attempted.wait(timeout=10) and not second.done()
            finally:
                allow_commit.set()
            first.result(timeout=10)
            second.result(timeout=10)
    finally:
        allow_commit.set()
        event.remove(engine, "commit", pause_first)
        event.remove(engine, "before_cursor_execute", capture_second)
    with factory() as session:
        if operation == "store":
            store = session.get(Store, 1)
            assert store is not None and store.city == "合成城市2"
        else:
            profiles = list(session.scalars(select(UserProfile).where(UserProfile.user_id == 2)))
            assert len(profiles) == 1
            assert profiles[0].join_time is not None and profiles[0].join_time.day == 2
            assert profiles[0].expire_date is not None and profiles[0].expire_date.day == 2


@pytest.mark.parametrize("operation", ["store", "membership"])
def test_busy_manager_write_returns_bounded_503_without_retry_or_partial_changes(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    engine, factory = manager_database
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

    event.listen(write_engine, "connect", shorten_timeout)
    event.listen(write_engine, "before_cursor_execute", capture)
    application = create_app(settings)

    def own_writer() -> Iterator[Session]:
        with write_factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = own_writer
    original = _snapshot(factory)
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
            assert monotonic() - started < 2 and attempts == ["BEGIN IMMEDIATE"]
            assert "locked" not in response.text and "sys_user" not in response.text
            assert _snapshot(factory) == original
            assert _http(client, operation, _token(settings)).status_code == 200
    finally:
        write_engine.dispose()


@pytest.mark.parametrize("operation", ["store", "membership"])
def test_manager_service_rejects_session_with_preexisting_auth_transaction(
    settings: Settings,
    manager_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    _, factory = manager_database
    original = _snapshot(factory)
    with factory() as session:
        assert session.get(User, 1) is not None
        with pytest.raises(TransactionStateError):
            _call(operation, session, _token(settings), settings)
    assert _snapshot(factory) == original
