from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    AccessRule,
    AuthenticatedUser,
    is_public_route,
    require_access,
    require_current_store,
    require_managed_member,
    require_permission,
    require_role,
    require_self,
)
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory
from app.main import create_app
from app.models import (
    Permission,
    Province,
    RolePermission,
    Store,
    TokenRevocation,
    User,
    UserStore,
)
from app.models.base import utc_now
from app.schemas.common import Envelope
from app.services.auth import token_digest


@pytest.fixture
def authorization_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)

    with factory() as session:
        session.add(Province(province_id=1, province_name="测试省"))
        session.flush()
        session.add_all(
            [
                Store(store_id=1, store_name="一店", store_type=1, province_id=1),
                Store(store_id=2, store_name="二店", store_type=1, province_id=1),
            ]
        )
        session.flush()
        for user_id, key, role_id in (
            (1, "admin", 1),
            (2, "manager_old", 2),
            (3, "manager_one", 2),
            (4, "member_one", 3),
            (5, "member_moved", 3),
            (6, "coach_one", 4),
            (7, "manager_unbound", 2),
        ):
            user = User(
                user_id=user_id,
                role_id=role_id,
                username=key,
                username_key=key,
                password="unused-test-hash",
                status=1,
                auth_version=1,
            )
            session.add(user)
        session.flush()
        session.add_all(
            [
                UserStore(id=1, user_id=2, role_id=2, store_id=1),
                UserStore(id=2, user_id=2, role_id=3, store_id=2),
                UserStore(id=3, user_id=3, role_id=2, store_id=1),
                UserStore(id=4, user_id=4, role_id=4, store_id=1),
                UserStore(id=5, user_id=5, role_id=3, store_id=1),
                UserStore(id=6, user_id=5, role_id=3, store_id=2),
                UserStore(id=7, user_id=6, role_id=3, store_id=1),
                UserStore(id=8, user_id=7, role_id=2, store_id=1),
                UserStore(id=9, user_id=7, role_id=2, store_id=None),
            ]
        )
        session.commit()
    engine.dispose()

    application = create_app(settings)

    def admin_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_role(1))],
        _: Annotated[AuthenticatedUser, Depends(require_permission("admin:select"))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def manager_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_role(2))],
        _: Annotated[AuthenticatedUser, Depends(require_permission("manager:select"))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def manager_write_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_role(2))],
        _: Annotated[AuthenticatedUser, Depends(require_permission("manager:store:update"))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def legacy_read_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_access(AccessRule.LEGACY_READ))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def me_profile_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_access(AccessRule.ME_PROFILE))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def profile_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_access(AccessRule.PROFILE))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def schedule_endpoint(
        current_user: Annotated[
            AuthenticatedUser, Depends(require_access(AccessRule.MEMBER_SCHEDULE))
        ],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def profile_write_endpoint(
        current_user: Annotated[
            AuthenticatedUser, Depends(require_access(AccessRule.PROFILE_WRITE))
        ],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def self_write_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_access(AccessRule.SELF_WRITE))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def self_endpoint(
        current_user: Annotated[AuthenticatedUser, Depends(require_self("userId"))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": current_user.user_id})

    def store_endpoint(
        store_id: Annotated[int, Depends(require_current_store)],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"storeId": store_id})

    def managed_member_endpoint(
        member_id: Annotated[int, Depends(require_managed_member("userId"))],
    ) -> Envelope[dict[str, int]]:
        return Envelope(code=200, message="操作成功", data={"userId": member_id})

    def future_public_endpoint() -> dict[str, bool]:
        return {"reached": True}

    application.add_api_route("/api/test/admin", admin_endpoint, methods=["GET"])
    application.add_api_route("/api/test/manager", manager_endpoint, methods=["GET"])
    application.add_api_route("/api/test/manager-write", manager_write_endpoint, methods=["POST"])
    application.add_api_route("/api/test/legacy", legacy_read_endpoint, methods=["GET"])
    application.add_api_route("/api/test/me-profile", me_profile_endpoint, methods=["GET"])
    application.add_api_route("/api/test/profile", profile_endpoint, methods=["GET"])
    application.add_api_route("/api/test/schedule", schedule_endpoint, methods=["GET"])
    application.add_api_route("/api/test/profile-write", profile_write_endpoint, methods=["POST"])
    application.add_api_route("/api/test/self-write", self_write_endpoint, methods=["POST"])
    application.add_api_route("/api/test/self/{userId}", self_endpoint, methods=["GET"])
    application.add_api_route("/api/test/store", store_endpoint, methods=["GET"])
    application.add_api_route(
        "/api/test/managed/{userId}", managed_member_endpoint, methods=["GET"]
    )
    application.add_api_route("/api/index/future-read", future_public_endpoint, methods=["GET"])
    application.add_api_route("/api/index/slogans", future_public_endpoint, methods=["POST"])
    application.add_api_route("/api/index/stores/export", future_public_endpoint, methods=["GET"])
    # 新静态测试路由先于真实动态门店路由，验证白名单按已匹配模板而非形状放行。
    application.router.routes.insert(0, application.router.routes.pop())
    application.add_api_route("/avatar/{imageId}", future_public_endpoint, methods=["POST"])
    application.add_api_route("/future/business-route", future_public_endpoint, methods=["GET"])

    with TestClient(application) as client:
        yield client, application


def _token(settings: Settings, user_id: int, *, auth_version: int = 1) -> str:
    issued_at = datetime.now(UTC).replace(microsecond=0)
    expires_at = issued_at + timedelta(minutes=10)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid.uuid4()),
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "iss": "joyfit",
            "aud": "joyfit-api",
            "authVersion": auth_version,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("user_id", [1, 2, 3, 4, 5, 6, 7])
def test_me_returns_only_safe_current_identity_and_permissions(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int
) -> None:
    client, _ = authorization_app
    response = client.get("/api/me", headers=_headers(_token(settings, user_id)))
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert set(data) == {"user", "permissions"}
    assert data["user"]["userId"] == user_id
    assert "password" not in response.text
    assert "authVersion" not in response.text
    assert data["permissions"] == sorted(data["permissions"])


@pytest.mark.parametrize(
    ("user_id", "path", "expected_status"),
    [
        (1, "/api/test/admin", 200),
        (2, "/api/test/admin", 403),
        (3, "/api/test/admin", 403),
        (4, "/api/test/admin", 403),
        (5, "/api/test/admin", 403),
        (6, "/api/test/admin", 403),
        (7, "/api/test/admin", 403),
        (2, "/api/test/manager", 200),
        (3, "/api/test/manager", 200),
        (1, "/api/test/manager", 403),
        (4, "/api/test/manager", 403),
    ],
)
def test_role_and_exact_permission_are_both_required(
    authorization_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    path: str,
    expected_status: int,
) -> None:
    client, application = authorization_app
    if user_id == 2 and path == "/api/test/admin":
        with Session(application.state.engine) as session:
            admin_permission_id = session.scalar(
                select(Permission.id).where(Permission.permission_code == "admin:select")
            )
            assert admin_permission_id is not None
            session.add(RolePermission(role_id=2, permission_id=admin_permission_id))
            session.commit()
    response = client.get(path, headers=_headers(_token(settings, user_id)))
    assert response.status_code == response.json()["code"] == expected_status


def test_read_permission_does_not_imply_write_and_revocation_is_immediate(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = authorization_app
    token = _token(settings, 3)
    assert client.get("/api/test/manager", headers=_headers(token)).status_code == 200
    assert client.post("/api/test/manager-write", headers=_headers(token)).status_code == 200

    with Session(application.state.engine) as session:
        permission_id = session.scalar(
            select(Permission.id).where(Permission.permission_code == "manager:store:update")
        )
        assert permission_id is not None
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == 2,
                RolePermission.permission_id == permission_id,
            )
        )
        session.commit()

    assert client.get("/api/test/manager", headers=_headers(token)).status_code == 200
    denied = client.post("/api/test/manager-write", headers=_headers(token))
    assert denied.status_code == denied.json()["code"] == 403


def test_access_rules_keep_role_aware_unions(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = authorization_app
    with Session(application.state.engine) as session:
        permission_ids = set(
            session.scalars(
                select(Permission.id).where(
                    Permission.permission_code.in_({"profile:all", "profile:update"})
                )
            )
        )
        session.execute(
            delete(RolePermission).where(RolePermission.permission_id.in_(permission_ids))
        )
        session.commit()

    for user_id in (2, 3, 4, 6):
        response = client.get("/api/test/legacy", headers=_headers(_token(settings, user_id)))
        assert response.status_code == 200
    admin = _headers(_token(settings, 1))
    manager = _headers(_token(settings, 2))
    member = _headers(_token(settings, 4))
    assert client.get("/api/test/legacy", headers=admin).status_code == 403
    assert client.get("/api/test/profile", headers=manager).status_code == 403
    assert client.get("/api/test/schedule", headers=manager).status_code == 403
    assert client.get("/api/test/schedule", headers=member).status_code == 200
    assert client.post("/api/test/profile-write", headers=manager).status_code == 403
    assert client.post("/api/test/self-write", headers=manager).status_code == 200
    assert client.post("/api/test/self-write", headers=member).status_code == 200
    assert client.post("/api/test/self-write", headers=admin).status_code == 403

    assert client.get("/api/test/me-profile", headers=admin).status_code == 200


def test_self_check_and_current_store_use_trusted_identity_and_latest_relation(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = authorization_app
    manager = _token(settings, 2)
    self_response = client.get("/api/test/self/2", headers=_headers(manager))
    assert self_response.status_code == 200
    other_response = client.get("/api/test/self/4", headers=_headers(manager))
    assert other_response.status_code == other_response.json()["code"] == 403
    invalid_self_id = client.get("/api/test/self/0", headers=_headers(manager))
    assert invalid_self_id.status_code == invalid_self_id.json()["code"] == 400
    current_store = client.get("/api/test/store", headers=_headers(manager))
    assert current_store.status_code == 200
    assert current_store.json()["data"]["storeId"] == 2

    unbound = client.get("/api/test/store", headers=_headers(_token(settings, 7)))
    assert unbound.status_code == unbound.json()["code"] == 403


@pytest.mark.parametrize(
    ("manager_id", "member_id", "expected_status"),
    [
        (3, 4, 200),
        (2, 4, 403),
        (2, 5, 200),
        (3, 5, 403),
        (3, 6, 403),
        (3, 999, 404),
        (3, 0, 400),
        (1, 4, 403),
    ],
)
def test_managed_member_requires_current_manager_and_member_store(
    authorization_app: tuple[TestClient, FastAPI],
    settings: Settings,
    manager_id: int,
    member_id: int,
    expected_status: int,
) -> None:
    client, _ = authorization_app
    response = client.get(
        f"/api/test/managed/{member_id}", headers=_headers(_token(settings, manager_id))
    )
    assert response.status_code == response.json()["code"] == expected_status


def test_latest_null_manager_relation_does_not_fall_back_to_history(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = authorization_app
    with Session(application.state.engine) as session:
        session.add(UserStore(user_id=3, role_id=2, store_id=None))
        session.commit()

    manager_without_store = client.get("/api/test/managed/4", headers=_headers(_token(settings, 3)))
    assert manager_without_store.status_code == manager_without_store.json()["code"] == 403


@pytest.mark.parametrize("change", ["unbound", "coach"])
def test_managed_member_checks_latest_binding_and_current_account_role(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings, change: str
) -> None:
    client, application = authorization_app
    with Session(application.state.engine) as session:
        if change == "unbound":
            session.add(UserStore(user_id=4, role_id=3, store_id=None))
        else:
            member = session.get(User, 4)
            assert member is not None
            member.role_id = 4
        session.commit()

    response = client.get("/api/test/managed/4", headers=_headers(_token(settings, 3)))
    assert response.status_code == response.json()["code"] == 403


@pytest.mark.parametrize("invalid_id", ["-1", "9223372036854775808", "abc", "１２"])
@pytest.mark.parametrize("path", ["self", "managed"])
def test_object_ids_are_bounded_positive_ascii_integers(
    authorization_app: tuple[TestClient, FastAPI],
    settings: Settings,
    invalid_id: str,
    path: str,
) -> None:
    client, _ = authorization_app
    response = client.get(f"/api/test/{path}/{invalid_id}", headers=_headers(_token(settings, 3)))
    assert response.status_code == response.json()["code"] == 400


def test_write_permission_does_not_imply_read_or_admin_superpowers(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = authorization_app
    with Session(application.state.engine) as session:
        read_ids = select(Permission.id).where(
            Permission.permission_code.in_({"admin:select", "manager:select"})
        )
        session.execute(delete(RolePermission).where(RolePermission.permission_id.in_(read_ids)))
        session.commit()

    manager = _headers(_token(settings, 3))
    assert client.get("/api/test/manager", headers=manager).status_code == 403
    assert client.post("/api/test/manager-write", headers=manager).status_code == 200
    admin = _headers(_token(settings, 1))
    assert client.get("/api/test/admin", headers=admin).status_code == 403
    assert client.get("/api/me", headers=admin).status_code == 200


@pytest.mark.parametrize(
    ("user_id", "role_id", "grant"),
    [
        (1, 1, "manager:select"),
        (2, 2, "member:select"),
        (2, 2, "member:self:update"),
        (4, 3, "manager:self:update"),
    ],
)
def test_misassigned_role_specific_permissions_do_not_expand_self_access(
    authorization_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    grant: str,
) -> None:
    client, application = authorization_app
    with Session(application.state.engine) as session:
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        permission_id = session.scalar(
            select(Permission.id).where(Permission.permission_code == grant)
        )
        assert permission_id is not None
        session.add(RolePermission(role_id=role_id, permission_id=permission_id))
        session.commit()

    headers = _headers(_token(settings, user_id))
    assert client.get("/api/test/legacy", headers=headers).status_code == 403
    assert client.get("/api/test/schedule", headers=headers).status_code == 403
    assert client.post("/api/test/self-write", headers=headers).status_code == 403


def test_logout_revocation_survives_app_restart_for_protected_requests(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = authorization_app
    headers = _headers(_token(settings, 4))
    assert client.get("/api/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    with TestClient(create_app(settings)) as restarted:
        response = restarted.get("/api/me", headers=headers)
        assert response.status_code == response.json()["code"] == 401


@pytest.mark.parametrize("failure", ["revoked", "disabled", "stale_version"])
def test_protected_requests_reject_revoked_disabled_and_stale_sessions(
    authorization_app: tuple[TestClient, FastAPI],
    settings: Settings,
    failure: str,
) -> None:
    client, application = authorization_app
    token = _token(settings, 4)
    with Session(application.state.engine) as session:
        user = session.get(User, 4)
        assert user is not None
        if failure == "revoked":
            session.add(
                TokenRevocation(
                    token_hash=token_digest(token),
                    expires_at=utc_now() + timedelta(minutes=10),
                )
            )
        elif failure == "disabled":
            user.status = 0
        else:
            user.auth_version += 1
        session.commit()

    response = client.get("/api/me", headers=_headers(token))
    assert response.status_code == response.json()["code"] == 401


def test_public_allowlist_matches_method_and_full_route_shape(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = authorization_app
    assert is_public_route("GET", "/api/index/stores/{storeId}")
    assert not is_public_route("POST", "/api/index/stores/{storeId}")
    assert not is_public_route("GET", "/api/index/future-read")
    assert client.get("/api/health/live").status_code == 200
    assert client.get("/api/index/stores/1").status_code == 200
    assert client.get("/api/index/stores/12").status_code == 404
    assert client.get("/api/index/stores/export").status_code == 401
    assert client.get("/api/index/future-read").status_code == 401
    assert client.post("/api/index/slogans").status_code == 401
    # 图片GET已由步骤09真实实现，不再用同路径空成功占位。
    with Image.new("RGB", (1, 1)) as image:
        image.save(settings.avatar_dir / "example-image.png")
    assert client.get("/avatar/example-image.png").status_code == 200
    assert client.get("/avatar/missing.png").status_code == 404
    assert client.post("/avatar/example-image.png").status_code == 401
    assert client.get("/future/business-route").status_code == 401
    assert client.get("/docs").status_code == 200
    assert (
        client.get("/api/index/future-read", headers=_headers(_token(settings, 4))).status_code
        == 200
    )


def test_database_failure_does_not_authorize_protected_request(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    from sqlalchemy import event

    client, application = authorization_app
    engine: Engine = application.state.engine
    token = _token(settings, 4)

    def fail_user_lookup(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if "FROM sys_user" in statement:
            raise sqlite3.OperationalError("injected authorization database failure")

    event.listen(engine, "before_cursor_execute", fail_user_lookup)
    try:
        response = client.get("/api/me", headers=_headers(token))
    finally:
        event.remove(engine, "before_cursor_execute", fail_user_lookup)

    assert response.status_code == response.json()["code"] == 500
    assert "injected authorization database failure" not in response.text


def test_current_user_dependency_does_not_cache_permissions_between_requests(
    authorization_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = authorization_app
    token = _token(settings, 3)
    first = client.get("/api/me", headers=_headers(token))
    assert first.status_code == 200
    before = first.json()["data"]["permissions"]

    with Session(application.state.engine) as session:
        permission_id = session.scalar(
            select(Permission.id).where(Permission.permission_code == "profile:all")
        )
        assert permission_id is not None
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == 2,
                RolePermission.permission_id == permission_id,
            )
        )
        session.commit()

    second = client.get("/api/me", headers=_headers(token))
    assert second.status_code == second.json()["code"] == 200
    after = second.json()["data"]["permissions"]
    assert before != after
    assert "profile:all" in before
    assert "profile:all" not in after
