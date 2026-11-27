from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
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
        assert set(schema["paths"]) == {"/api/health/live", "/api/health/ready"}
        assert "503" in schema["paths"]["/api/health/ready"]["get"]["responses"]
        assert all("422" not in item["get"]["responses"] for item in schema["paths"].values())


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
