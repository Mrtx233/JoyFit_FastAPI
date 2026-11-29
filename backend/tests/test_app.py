import sqlite3
from pathlib import Path
from typing import NoReturn

import pytest
from alembic.script.revision import RevisionError
from alembic.util.exc import CommandError
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.migrations import migrate_database
from app.main import create_app
from tests.conftest import TEST_KEY


def test_factory_lifespan_health_and_no_database(settings: Settings) -> None:
    application = create_app(settings)
    assert not settings.runtime_dir.exists()
    with TestClient(application) as client:
        live = client.get("/api/health/live")
        assert live.status_code == 200
        assert set(live.json()) == {"code", "message", "data", "timestamp"}
        assert live.json()["data"] == {"status": "ok"}
        assert live.json()["code"] == live.status_code
        assert live.json()["timestamp"].endswith("Z")
        ready = client.get("/api/health/ready")
        assert ready.status_code == ready.json()["code"] == 503
        assert ready.json()["data"] == {"status": "notReady"}
        assert TEST_KEY not in live.text + ready.text
        assert str(settings.runtime_dir) not in live.text + ready.text
        for directory in (
            settings.database_path.parent,
            settings.avatar_dir,
            settings.runtime_dir / "logs",
            settings.runtime_dir / "backups",
        ):
            assert directory.is_dir()
        assert not settings.database_path.exists()


def test_factories_are_isolated(settings: Settings, tmp_path: Path) -> None:
    second = Settings(_env_file=None, jwt_secret=TEST_KEY, runtime_dir=tmp_path / "other")
    first_app, second_app = create_app(settings), create_app(second)
    with TestClient(first_app), TestClient(second_app):
        assert first_app.state.settings.runtime_dir != second_app.state.settings.runtime_dir
        assert settings.runtime_dir.is_dir() and second.runtime_dir.is_dir()


def test_framework_errors_and_openapi(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        for method, path, status in (
            ("get", "/api/missing", 404),
            ("post", "/api/health/live", 405),
        ):
            response = client.request(method, path)
            assert response.status_code == response.json()["code"] == status
            assert response.json()["data"] is None
            assert "detail" not in response.json()
            if status == 405:
                assert "GET" in response.headers["allow"]
        schema = client.get("/openapi.json").json()
        assert {path: set(item) for path, item in schema["paths"].items()} == {
            "/api/admin/slogans": {"get", "post"},
            "/api/admin/slogans/{sloganId}": {"get", "patch", "delete"},
            "/api/admin/activities": {"get", "post"},
            "/api/admin/activities/{eventId}": {"get", "patch", "delete"},
            "/api/admin/store-provinces": {"get", "post"},
            "/api/admin/store-provinces/{provinceId}": {"get", "patch", "delete"},
            "/api/admin/stores": {"get", "post"},
            "/api/admin/stores/{storeId}": {"get", "patch", "delete"},
            "/api/admin/action-categories": {"get", "post"},
            "/api/admin/action-categories/{categoryId}": {"get", "patch", "delete"},
            "/api/admin/actions": {"get", "post"},
            "/api/admin/actions/{actionId}": {"get", "patch", "delete"},
            "/api/admin/course-categories": {"get", "post"},
            "/api/admin/course-categories/{categoryId}": {"get", "patch", "delete"},
            "/api/admin/courses": {"get", "post"},
            "/api/admin/courses/{courseId}": {"get", "patch", "delete"},
            "/api/admin/users": {"get", "post"},
            "/api/admin/users/role-counts": {"get"},
            "/api/admin/users/batch": {"patch"},
            "/api/admin/users/{userId}": {"get", "patch", "delete"},
            "/api/admin/users/{userId}/store": {"put"},
            "/api/admin/statistics": {"get"},
            "/api/health/live": {"get"},
            "/api/health/ready": {"get"},
            "/api/auth/register": {"post"},
            "/api/auth/login": {"post"},
            "/api/auth/refresh": {"post"},
            "/api/auth/logout": {"post"},
            "/api/me": {"get"},
            "/api/me/profile": {"get", "patch"},
            "/api/me/password": {"put"},
            "/api/me/store": {"get"},
            "/api/me/store-relations": {"get"},
            "/api/me/action-favorites": {"get"},
            "/api/me/action-favorites/status": {"get"},
            "/api/me/action-favorites/{actionId}": {"put", "delete"},
            "/api/me/course-favorites": {"get"},
            "/api/me/course-favorites/status": {"get"},
            "/api/me/course-favorites/{courseId}": {"put", "delete"},
            "/api/me/forum/posts": {"get"},
            "/api/me/forum/comments": {"get"},
            "/api/me/forum/likes": {"get"},
            "/api/me/forum/like-status": {"get"},
            "/api/forum/posts": {"post"},
            "/api/forum/posts/{postId}/comments": {"post"},
            "/api/forum/posts/{postId}/like": {"put", "delete"},
            "/api/manager/store": {"get", "patch"},
            "/api/manager/store/users": {"get"},
            "/api/manager/store/user-counts": {"get"},
            "/api/manager/members/{userId}/membership": {"put"},
            "/api/manager/store-course-schedules": {"get", "post"},
            "/api/manager/store-course-schedules/{scheduleId}": {"get", "patch", "delete"},
            "/api/me/store-course-schedules": {"get"},
            "/api/uploads/images": {"post"},
            "/uploads/avatar/{imageId}": {"get", "head"},
            "/avatar/{imageId}": {"get", "head"},
            "/api/index/slogans": {"get"},
            "/api/index/provinces": {"get"},
            "/api/index/stores": {"get"},
            "/api/index/stores/{storeId}": {"get"},
            "/api/index/action-categories": {"get"},
            "/api/index/actions": {"get"},
            "/api/index/actions/{actionId}": {"get"},
            "/api/index/course-categories": {"get"},
            "/api/index/courses": {"get"},
            "/api/index/courses/{courseId}": {"get"},
            "/api/index/activities": {"get"},
            "/api/index/activities/{eventId}": {"get"},
            "/api/index/forum/posts": {"get"},
            "/api/index/forum/posts/{postId}": {"get"},
            "/api/index/forum/posts/{postId}/comments": {"get"},
            "/api/index/forum/posts/{postId}/likes": {"get"},
        }
        assert "503" in schema["paths"]["/api/health/ready"]["get"]["responses"]
        for path, path_item in schema["paths"].items():
            if not path.startswith("/api/"):
                continue
            for operation in path_item.values():
                assert "422" not in operation["responses"]
                assert "400" in operation["responses"]


def test_cors_explicit_patch_preflight(settings: Settings) -> None:
    settings.cors_origins = ["https://ui.example.invalid"]
    with TestClient(create_app(settings)) as client:
        headers = {
            "Origin": "https://ui.example.invalid",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization,content-type",
        }
        response = client.options("/api/health/live", headers=headers)
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == headers["Origin"]
        assert "PATCH" in response.headers["access-control-allow-methods"]
        headers["Origin"] = "https://other.example.invalid"
        response = client.options("/api/health/live", headers=headers)
        assert "access-control-allow-origin" not in response.headers


def test_no_cors_by_default(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health/live", headers={"Origin": "https://other.invalid"})
        assert "access-control-allow-origin" not in response.headers


def test_readiness_transitions_only_after_explicit_migration(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health/ready").status_code == 503
        assert not settings.database_path.exists()
        migrate_database(settings.database_path)
        response = client.get("/api/health/ready")
        assert response.status_code == response.json()["code"] == 200
        assert response.json()["data"] == {"status": "ready"}
        assert response.json()["timestamp"].endswith("Z")
        assert str(settings.database_path) not in response.text
        assert TEST_KEY not in response.text


@pytest.mark.parametrize("damage", ["version", "table", "column", "orphan", "invalidFile"])
def test_readiness_fails_closed_for_incomplete_or_invalid_database(
    settings: Settings, damage: str
) -> None:
    migrate_database(settings.database_path)
    if damage == "invalidFile":
        settings.database_path.write_text("not a sqlite database", encoding="utf-8")
    else:
        # 仅在测试库注入损坏；生产连接从不关闭外键或伪造迁移版本。
        with sqlite3.connect(settings.database_path) as connection:
            if damage == "version":
                connection.execute("UPDATE alembic_version SET version_num='unknown_revision'")
            elif damage == "table":
                connection.execute("DROP TABLE t_forum_like")
            elif damage == "column":
                connection.execute(
                    "ALTER TABLE t_course RENAME COLUMN description TO missing_description"
                )
            elif damage == "orphan":
                connection.execute(
                    "INSERT INTO sys_role_permission(role_id, permission_id) VALUES (3,999)"
                )
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health/ready")
        assert response.status_code == response.json()["code"] == 503
        assert response.json()["data"] == {"status": "notReady"}
        assert str(settings.database_path) not in response.text
        assert "unknown_revision" not in response.text
        assert client.get("/api/health/live").status_code == 200


@pytest.mark.parametrize("error_class", [CommandError, RevisionError])
def test_readiness_hides_broken_migration_configuration(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, error_class: type[Exception]
) -> None:
    migrate_database(settings.database_path)

    def fail_configuration(*args: object, **kwargs: object) -> NoReturn:
        raise error_class("private migration directory must never reach HTTP")

    monkeypatch.setattr("app.db.health.ScriptDirectory.from_config", fail_configuration)
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health/ready")
        assert response.status_code == response.json()["code"] == 503
        assert "private" not in response.text
        assert "directory" not in response.text
