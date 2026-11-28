"""真实文件库的写事务授权复核、并发约束和失败原子性。"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any
from uuid import uuid4

import bcrypt
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiError
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import RolePermission, TokenRevocation, User, UserProfile
from app.schemas.profile import ProfilePatch
from app.services.auth import token_digest
from app.services.profile import update_profile


def _token(settings: Settings, user_id: int = 1) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


@pytest.fixture
def write_database(settings: Settings) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session:
        session.add_all(
            [
                User(
                    user_id=i,
                    role_id=3,
                    username=f"Writer{i}",
                    username_key=f"writer{i}",
                    password=bcrypt.hashpw(
                        b"Synthetic transaction fixture", bcrypt.gensalt(4)
                    ).decode(),
                    status=1,
                    auth_version=1,
                )
                for i in (1, 2)
            ]
        )
        session.flush()
        session.add(UserProfile(user_id=1, intro="before"))
        session.commit()
    yield engine, factory
    engine.dispose()


@pytest.mark.parametrize("change", ["permission", "disabled", "version", "revoked"])
@pytest.mark.parametrize("operation", ["profile", "password"])
def test_http_write_rechecks_session_and_grant_after_initial_guard(
    settings: Settings,
    write_database: tuple[Engine, sessionmaker[Session]],
    change: str,
    operation: str,
) -> None:
    _, factory = write_database
    token = _token(settings)
    application = create_app(settings)

    def mutate_then_open_write_session() -> Iterator[Session]:
        # 此依赖在正式默认守卫之后执行；另一个连接在写事务前改变授权。
        with factory() as mutator:
            user = mutator.get(User, 1)
            assert user is not None
            if change == "permission":
                mutator.execute(delete(RolePermission).where(RolePermission.role_id == 3))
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
            mutator.commit()
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_open_write_session
    with TestClient(application) as client:
        headers = {"Authorization": f"Bearer {token}"}
        if operation == "profile":
            response = client.patch("/api/me/profile", headers=headers, json={"intro": "after"})
        else:
            response = client.put(
                "/api/me/password",
                headers=headers,
                json={
                    "oldPassword": "Synthetic transaction fixture",
                    "newPassword": "Replacement fixture",
                    "confirmNewPassword": "Replacement fixture",
                },
            )
    assert (
        response.status_code == response.json()["code"] == (403 if change == "permission" else 401)
    )
    with factory() as session:
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == 1))
        assert profile is not None and profile.intro == "before"
        user = session.get(User, 1)
        assert user is not None and user.username == "Writer1"
        assert bcrypt.checkpw(b"Synthetic transaction fixture", user.password.encode())


def test_concurrent_username_change_consumes_old_credential_version_once(
    settings: Settings, write_database: tuple[Engine, sessionmaker[Session]]
) -> None:
    _, factory = write_database
    token = _token(settings)
    barrier = Barrier(2)

    def rename(value: str) -> tuple[int, str]:
        with factory() as session:
            barrier.wait(timeout=10)
            try:
                result = update_profile(
                    session,
                    token,
                    settings,
                    ProfilePatch.model_validate({"username": value, "intro": value}),
                )
                assert result.reauth_required
                return 200, value
            except ApiError as error:
                return error.status_code, value

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(rename, ("FirstWriter", "SecondWriter")))
    assert sorted(status for status, _ in results) == [200, 401]
    winner = next(name for status, name in results if status == 200)
    with factory() as session:
        user = session.get(User, 1)
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == 1))
        assert user is not None and user.username == winner and user.auth_version == 2
        assert profile is not None and profile.intro == winner


def test_concurrent_casefold_name_claim_is_unique_across_independent_connections(
    settings: Settings, write_database: tuple[Engine, sessionmaker[Session]]
) -> None:
    _, factory = write_database
    barrier = Barrier(2)

    def rename(user_id: int) -> int:
        token = _token(settings, user_id)
        with factory() as session:
            barrier.wait(timeout=10)
            try:
                update_profile(
                    session,
                    token,
                    settings,
                    ProfilePatch.model_validate(
                        {"username": "Straße" if user_id == 1 else "STRASSE"}
                    ),
                )
                return 200
            except ApiError as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(rename, (1, 2)))
    assert sorted(results) == [200, 409]
    with factory() as session:
        users = list(session.scalars(select(User).order_by(User.user_id)))
        assert sum(user.username_key == "strasse" for user in users) == 1
        assert sorted(user.auth_version for user in users) == [1, 2]


def test_profile_and_credential_version_roll_back_when_profile_sql_fails(
    settings: Settings, write_database: tuple[Engine, sessionmaker[Session]]
) -> None:
    engine, factory = write_database
    token = _token(settings)

    def fail_profile_write(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.startswith("UPDATE sys_user_profile"):
            raise RuntimeError("synthetic profile failure")

    event.listen(engine, "before_cursor_execute", fail_profile_write)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic profile failure"):
            update_profile(
                session,
                token,
                settings,
                ProfilePatch.model_validate({"username": "RolledBack", "intro": "must roll back"}),
            )
    finally:
        event.remove(engine, "before_cursor_execute", fail_profile_write)
    with factory() as session:
        user = session.get(User, 1)
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == 1))
        assert user is not None and user.username == "Writer1" and user.auth_version == 1
        assert profile is not None and profile.intro == "before"
    with factory() as session:
        assert (
            update_profile(
                session,
                token,
                settings,
                ProfilePatch.model_validate({"intro": "old token remains valid after rollback"}),
            ).reauth_required
            is False
        )
