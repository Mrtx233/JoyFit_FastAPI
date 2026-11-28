from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from typing import Any, cast

import bcrypt
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory
from app.main import create_app
from app.models import Permission, RolePermission, TokenRevocation, User
from app.models.base import utc_now
from app.services.auth import (
    decode_access_token,
    refresh_session,
    token_digest,
)
from tests.conftest import TEST_KEY


@pytest.fixture(autouse=True)
def fast_real_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    original = bcrypt.gensalt

    def test_salt(rounds: int = 12, prefix: bytes = b"2b") -> bytes:
        assert rounds == 12
        return original(rounds=4, prefix=prefix)

    monkeypatch.setattr(bcrypt, "gensalt", test_salt)


@pytest.fixture
def auth_database(settings: Settings) -> Iterator[tuple[Engine, Any]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    yield engine, create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def auth_client(settings: Settings, auth_database: tuple[Engine, Any]) -> Iterator[TestClient]:
    application = create_app(settings)
    with TestClient(application) as client:
        yield client


def _register_payload(
    *,
    username: str = "  Step06Member  ",
    password: str = "pass phrase 6",
    phone: str = "13800000001",
) -> dict[str, str]:
    return {
        "username": username,
        "password": password,
        "confirmPassword": password,
        "phone": phone,
        "realName": "  测试会员  ",
    }


def _login(
    client: TestClient, username: str = "Step06Member", password: str = "pass phrase 6"
) -> str:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    token = response.json()["data"]["token"]
    assert isinstance(token, str)
    return token


def test_register_is_safe_casefolded_user_only_and_never_auto_logs_in(
    auth_client: TestClient, auth_database: tuple[Engine, Any]
) -> None:
    response = auth_client.post("/api/auth/register", json=_register_payload())
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert set(data) == {"userId", "roleId", "username", "realName", "phone", "status"}
    assert data["roleId"] == 3
    assert data["username"] == "Step06Member"
    assert data["realName"] == "测试会员"
    assert data["status"] == 1
    assert "password" not in response.text
    assert "authVersion" not in response.text
    assert "token" not in data

    engine, _ = auth_database
    with Session(engine) as session:
        user = session.get(User, data["userId"])
        assert user is not None and user.auth_version == 1 and user.status == 1
        assert session.scalar(select(func.count()).select_from(TokenRevocation)) == 0
        assert session.scalar(select(func.count()).select_from(Permission)) == 24
        assert (
            session.scalar(
                select(func.count()).select_from(RolePermission).where(RolePermission.role_id == 3)
            )
            == 9
        )


@pytest.mark.parametrize(
    ("body_update", "expected_status"),
    [
        ({"roleId": 1}, 400),
        ({"status": 0}, 400),
        ({"expireDate": "2030-01-01"}, 400),
        ({"confirmPassword": "not-the-same"}, 400),
        ({"phone": "123"}, 400),
    ],
)
def test_register_rejects_extra_privileged_fields_and_invalid_values(
    auth_client: TestClient, body_update: dict[str, object], expected_status: int
) -> None:
    response = auth_client.post(
        "/api/auth/register", json={**_register_payload(phone="13800000002"), **body_update}
    )
    assert response.status_code == response.json()["code"] == expected_status
    assert "password" not in response.text
    assert "pass phrase 6" not in response.text


def test_registration_unique_username_and_phone_conflicts_return_409(
    auth_client: TestClient,
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    duplicate_name = auth_client.post(
        "/api/auth/register",
        json=_register_payload(username="step06MEMBER", phone="13800000003"),
    )
    duplicate_phone = auth_client.post(
        "/api/auth/register",
        json=_register_payload(username="Different Member", phone="13800000001"),
    )
    for response in (duplicate_name, duplicate_phone):
        assert response.status_code == response.json()["code"] == 409
        assert "password" not in response.text


def test_registration_write_failure_does_not_leave_a_partial_account(
    auth_client: TestClient, auth_database: tuple[Engine, Any]
) -> None:
    from sqlalchemy import event

    engine, _ = auth_database
    with Session(engine) as session:
        existing_users = session.scalar(select(func.count()).select_from(User))

    def fail_user_insert(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if "INSERT INTO sys_user" in statement:
            raise sqlite3.OperationalError("injected write failure")

    application_engine: Engine = cast(FastAPI, auth_client.app).state.engine
    event.listen(application_engine, "before_cursor_execute", fail_user_insert)
    try:
        response = auth_client.post("/api/auth/register", json=_register_payload())
    finally:
        event.remove(application_engine, "before_cursor_execute", fail_user_insert)

    assert response.status_code == response.json()["code"] == 500
    assert "injected write failure" not in response.text
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == existing_users


@pytest.mark.parametrize(
    "password",
    ["短1", "中" * 25, "e\u0301" * 37 + "a"],
)
def test_registration_rejects_short_or_over_72_utf8_bytes(
    auth_client: TestClient, password: str
) -> None:
    response = auth_client.post(
        "/api/auth/register", json=_register_payload(password=password, phone="13800000004")
    )
    assert response.status_code == response.json()["code"] == 400


def test_registration_accepts_72_utf8_bytes_and_preserves_password_spaces(
    auth_client: TestClient, auth_database: tuple[Engine, Any]
) -> None:
    password = "中" * 24
    response = auth_client.post(
        "/api/auth/register", json=_register_payload(password=password, phone="13800000005")
    )
    assert response.status_code == 200
    login = auth_client.post(
        "/api/auth/login", json={"username": "Step06Member", "password": password}
    )
    assert login.status_code == 200
    assert "token" in login.json()["data"]

    spaced = _register_payload(
        username="SpacedPassword", password="  six chars  ", phone="13800000006"
    )
    assert auth_client.post("/api/auth/register", json=spaced).status_code == 200
    assert (
        auth_client.post(
            "/api/auth/login", json={"username": "SpacedPassword", "password": "  six chars  "}
        ).status_code
        == 200
    )
    assert (
        auth_client.post(
            "/api/auth/login", json={"username": "SpacedPassword", "password": "six chars"}
        ).status_code
        == 401
    )

    engine, _ = auth_database
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.username_key == "spacedpassword"))
        assert user is not None and not bcrypt.checkpw(b"six chars", user.password.encode())


def test_login_errors_do_not_disclose_account_state_or_hash(auth_client: TestClient) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    responses = [
        auth_client.post("/api/auth/login", json={"username": "missing", "password": "wrong"}),
        auth_client.post("/api/auth/login", json={"username": "Step06Member", "password": "wrong"}),
    ]
    for response in responses:
        assert response.status_code == response.json()["code"] == 401
        assert response.json()["message"] == responses[0].json()["message"]
        assert "wrong" not in response.text
        assert "password" not in response.text


def test_login_accepts_a_2a_bcrypt_hash_and_returns_database_permissions(
    auth_client: TestClient, settings: Settings, auth_database: tuple[Engine, Any]
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    engine, _ = auth_database
    test_password = b"Known Java format fixture password"
    compat_hash = bcrypt.hashpw(test_password, bcrypt.gensalt(rounds=12, prefix=b"2a")).decode()
    assert compat_hash.startswith("$2a$")
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.username_key == "step06member"))
        assert user is not None
        user.password = compat_hash
        session.commit()

    response = auth_client.post(
        "/api/auth/login",
        json={"username": "Step06Member", "password": test_password.decode()},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["tokenType"] == "Bearer"
    assert data["user"]["roleId"] == 3
    assert "profile:all" in data["permissions"]
    assert "member:select" in data["permissions"]
    assert "password" not in response.text and "authVersion" not in response.text
    claims = decode_access_token(data["token"], settings)
    assert claims.user_id == data["user"]["userId"]
    assert claims.auth_version == 1
    assert claims.expires_at > claims.issued_at


def test_login_of_disabled_user_is_same_401(
    auth_client: TestClient, auth_database: tuple[Engine, Any]
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    engine, _ = auth_database
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.username_key == "step06member"))
        assert user is not None
        user.status = 0
        user.auth_version += 1
        session.commit()
    response = auth_client.post(
        "/api/auth/login", json={"username": "Step06Member", "password": "pass phrase 6"}
    )
    assert response.status_code == response.json()["code"] == 401
    assert response.json()["message"] == "需要登录"


def test_refresh_is_atomic_logout_is_repeatable_and_revocation_survives_new_app(
    settings: Settings, auth_client: TestClient
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    old_token = _login(auth_client)
    refreshed = auth_client.post(
        "/api/auth/refresh", headers={"Authorization": f"Bearer {old_token}"}
    )
    assert refreshed.status_code == refreshed.json()["code"] == 200
    new_token = refreshed.json()["data"]["token"]
    assert new_token != old_token
    old_refresh = auth_client.post(
        "/api/auth/refresh", headers={"Authorization": f"Bearer {old_token}"}
    )
    assert old_refresh.status_code == old_refresh.json()["code"] == 401

    assert (
        auth_client.post(
            "/api/auth/logout", headers={"Authorization": f"Bearer {new_token}"}
        ).status_code
        == 200
    )
    repeated_logout = auth_client.post(
        "/api/auth/logout", headers={"Authorization": f"Bearer {new_token}"}
    )
    assert repeated_logout.status_code == repeated_logout.json()["code"] == 200

    restarted_application = create_app(settings)
    with TestClient(restarted_application) as restarted_client:
        stale_refresh = restarted_client.post(
            "/api/auth/refresh", headers={"Authorization": f"Bearer {old_token}"}
        )
        stale_logout = restarted_client.post(
            "/api/auth/logout", headers={"Authorization": f"Bearer {new_token}"}
        )
        assert stale_refresh.status_code == stale_refresh.json()["code"] == 401
        assert stale_logout.status_code == stale_logout.json()["code"] == 200


def test_refresh_competition_across_independent_sessions_consumes_once(
    auth_client: TestClient, settings: Settings, auth_database: tuple[Engine, Any]
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    old_token = _login(auth_client)
    claims = decode_access_token(old_token, settings)
    _, factory = auth_database
    barrier = Barrier(2)

    def refresh_once() -> str | int:
        with factory() as session:
            barrier.wait(timeout=5)
            try:
                return refresh_session(session, old_token, claims, settings).token
            except ApiError as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: refresh_once(), range(2)))

    successful = [value for value in outcomes if isinstance(value, str)]
    rejected = [value for value in outcomes if isinstance(value, int)]
    assert len(successful) == 1 and rejected == [401]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(TokenRevocation)) == 1
        assert session.get(TokenRevocation, token_digest(old_token)) is not None


def test_refresh_storage_failure_rolls_back_and_never_returns_new_token(
    auth_client: TestClient, settings: Settings, auth_database: tuple[Engine, Any]
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    old_token = _login(auth_client)
    claims = decode_access_token(old_token, settings)
    engine, factory = auth_database

    def fail_revocation(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if "INSERT INTO sys_token_revocation" in statement:
            raise sqlite3.OperationalError("injected write failure")

    from sqlalchemy import event

    event.listen(engine, "before_cursor_execute", fail_revocation)
    try:
        with factory() as session, pytest.raises(OperationalError) as failure:
            refresh_session(session, old_token, claims, settings)
        assert isinstance(failure.value.orig, sqlite3.OperationalError)
    finally:
        event.remove(engine, "before_cursor_execute", fail_revocation)

    with factory() as session:
        assert session.scalar(select(func.count()).select_from(TokenRevocation)) == 0
        assert session.get(TokenRevocation, token_digest(old_token)) is None


def test_refresh_and_logout_reject_missing_expired_or_wrong_algorithm_tokens(
    auth_client: TestClient, settings: Settings
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    expired = jwt.encode(
        {
            "sub": "1",
            "userId": 1,
            "jti": "6a6b5307-bd40-4e94-8c20-a305f02e6a21",
            "iat": 100,
            "exp": 101,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        TEST_KEY,
        algorithm="HS256",
    )
    wrong_algorithm = jwt.encode(
        {
            "sub": "1",
            "userId": 1,
            "jti": "6a6b5307-bd40-4e94-8c20-a305f02e6a21",
            "iat": int(utc_now().timestamp()),
            "exp": int((utc_now() + timedelta(minutes=5)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        TEST_KEY,
        algorithm="HS384",
    )
    for token in ("not-a-token", expired, wrong_algorithm):
        for path in ("refresh", "logout"):
            response = auth_client.post(
                f"/api/auth/{path}", headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == response.json()["code"] == 401


def test_refresh_and_logout_reject_forged_or_inconsistent_claims(
    auth_client: TestClient,
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    valid_token = _login(auth_client)
    valid_claims = jwt.decode(
        valid_token,
        TEST_KEY,
        algorithms=["HS256"],
        options={"verify_aud": False},
    )
    inconsistent_claims = {**valid_claims, "sub": str(valid_claims["userId"] + 100)}
    inconsistent_token = jwt.encode(inconsistent_claims, TEST_KEY, algorithm="HS256")
    forged_token = jwt.encode(valid_claims, "unrelated signing key", algorithm="HS256")

    for token in (inconsistent_token, forged_token):
        for path in ("refresh", "logout"):
            response = auth_client.post(
                f"/api/auth/{path}", headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == response.json()["code"] == 401
            assert token not in response.text


def test_refresh_and_logout_reject_non_strict_bearer_headers(auth_client: TestClient) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    token = _login(auth_client)
    invalid_headers = (
        "Basic " + token,
        "Bearer",
        "Bearer  " + token,
        "Bearer\t" + token,
        "Bearer " + token + " ",
    )

    for value in invalid_headers:
        for path in ("refresh", "logout"):
            response = auth_client.post(f"/api/auth/{path}", headers={"Authorization": value})
            assert response.status_code == response.json()["code"] == 401


@pytest.mark.parametrize("invalid_state", ["disabled", "stale_version"])
def test_refresh_and_logout_reject_disabled_or_stale_credentials(
    auth_client: TestClient,
    auth_database: tuple[Engine, Any],
    invalid_state: str,
) -> None:
    assert auth_client.post("/api/auth/register", json=_register_payload()).status_code == 200
    token = _login(auth_client)
    engine, _ = auth_database
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.username_key == "step06member"))
        assert user is not None
        if invalid_state == "disabled":
            user.status = 0
        else:
            user.auth_version += 1
        session.commit()

    for endpoint in ("refresh", "logout"):
        response = auth_client.post(
            f"/api/auth/{endpoint}", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == response.json()["code"] == 401


def test_process_rate_limit_is_configured_bounded_and_returns_retry_after(
    settings: Settings,
) -> None:
    settings.auth_login_rate_limit = 1
    settings.auth_login_rate_window_seconds = 30
    migrate_database(settings.database_path)
    application = create_app(settings)
    with TestClient(application) as client:
        first = client.post("/api/auth/login", json={"username": "absent", "password": "wrong"})
        second = client.post("/api/auth/login", json={"username": "absent", "password": "wrong"})
        assert first.status_code == first.json()["code"] == 401
        assert second.status_code == second.json()["code"] == 429
        assert 1 <= int(second.headers["retry-after"]) <= 30
        assert "wrong" not in second.text


def test_revocation_pruning_is_explicit_and_removes_only_expired_rows(
    auth_database: tuple[Engine, Any], settings: Settings, tmp_path: Path
) -> None:
    from app.session_maintenance import prune_expired_revocations

    engine, _ = auth_database
    now = datetime(2030, 1, 1, tzinfo=UTC)
    with Session(engine) as session:
        session.add_all(
            [
                TokenRevocation(token_hash="a" * 64, expires_at=now - timedelta(seconds=1)),
                TokenRevocation(token_hash="b" * 64, expires_at=now + timedelta(seconds=1)),
            ]
        )
        session.commit()
    with pytest.raises(FileNotFoundError):
        prune_expired_revocations(tmp_path / "missing.db", now=now)
    assert prune_expired_revocations(settings.database_path, now=now) == 1
    with Session(engine) as session:
        assert session.get(TokenRevocation, "a" * 64) is None
        assert session.get(TokenRevocation, "b" * 64) is not None
