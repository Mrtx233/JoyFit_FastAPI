import sqlite3
from typing import Annotated

import pytest
from fastapi import APIRouter, Body, FastAPI, HTTPException, Path, Query
from fastapi.testclient import TestClient
from pydantic import Field
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import Settings
from app.core.errors import API_ERROR_STATUSES, ApiError
from app.core.security import default_auth_guard
from app.main import create_app
from app.schemas.common import ApiModel, Page, PageParams


class ProbeBody(ApiModel):
    height_cm: Annotated[float, Field(gt=0)]


def _probe_app(settings: Settings) -> FastAPI:
    application = create_app(settings)

    def allow_error_probe() -> None:
        # 错误映射探针独立于认证；正式守卫由授权集成测试覆盖。
        return None

    application.dependency_overrides[default_auth_guard] = allow_error_probe
    router = APIRouter(prefix="/api/probe")

    @router.post("/{item_id}")
    def validate_probe(
        item_id: Annotated[int, Path(gt=0)],
        page_params: Annotated[PageParams, Query()],
        payload: Annotated[ProbeBody, Body()],
    ) -> dict[str, int | float]:
        return {
            "itemId": item_id,
            "page": page_params.page,
            "heightCm": payload.height_cm,
        }

    @router.get("/conflict")
    def conflict_probe() -> None:
        raise ApiError(409)

    @router.get("/status/{status_code}")
    def mapped_status_probe(status_code: int) -> None:
        raise ApiError(status_code)

    @router.get("/integrity")
    def integrity_probe() -> None:
        raise IntegrityError("private SQL", {"password": "private-value"}, sqlite3.IntegrityError())

    @router.get("/busy")
    def busy_probe() -> None:
        raise OperationalError("private SQL", {}, sqlite3.OperationalError("database is locked"))

    @router.get("/full")
    def full_probe() -> None:
        raise OperationalError(
            "private SQL", {}, sqlite3.OperationalError("database or disk is full")
        )

    @router.get("/database-error")
    def database_error_probe() -> None:
        raise OperationalError("private SQL", {}, sqlite3.OperationalError("private detail"))

    @router.get("/unexpected")
    def unexpected_probe() -> None:
        raise RuntimeError("private stack, SQL, and credential")

    @router.get("/hidden-404")
    def hidden_404_probe() -> None:
        raise HTTPException(status_code=404, detail="private resource details")

    @router.get("/rate-limit")
    def rate_limit_probe() -> None:
        raise HTTPException(
            status_code=429,
            detail="private rate-limit details",
            headers={"Retry-After": "30", "X-Private": "must-not-pass"},
        )

    application.include_router(router)
    return application


def test_input_errors_are_safe_camel_case_envelopes_and_openapi_400(settings: Settings) -> None:
    with TestClient(_probe_app(settings)) as client:
        response = client.post(
            "/api/probe/0?page=0&privateQuery=never-echo",
            json={"height_cm": -1, "privateBody": "never-echo"},
        )
        assert response.status_code == response.json()["code"] == 400
        assert set(response.json()) == {"code", "message", "data", "timestamp"}
        assert response.json()["message"] == "请求参数无效"
        assert response.json()["data"]["errors"]
        fields = {item["field"] for item in response.json()["data"]["errors"]}
        assert "page" in fields
        assert "itemId" in fields
        assert "heightCm" in fields
        assert "privateBody" in fields
        assert "privateQuery" in fields
        assert "never-echo" not in response.text
        assert "privateQuery" in response.text
        assert "detail" not in response.json()
        assert response.json()["timestamp"].endswith("Z")

        schema = client.get("/openapi.json").json()
        operation = schema["paths"]["/api/probe/{item_id}"]["post"]
        assert "400" in operation["responses"]
        assert "422" not in operation["responses"]
        error_ref = operation["responses"]["400"]["content"]["application/json"]["schema"]["$ref"]
        error_name = error_ref.rsplit("/", maxsplit=1)[1]
        assert error_name in schema["components"]["schemas"]
        assert set(schema["components"]["schemas"][error_name]["properties"]) == {
            "code",
            "message",
            "data",
            "timestamp",
        }


def test_api_error_status_and_framework_headers_are_preserved_safely(settings: Settings) -> None:
    application = _probe_app(settings)
    router = APIRouter()

    @router.get("/api/probe/static/method")
    def method_probe() -> dict[str, bool]:
        return {"ok": True}

    application.include_router(router)
    with TestClient(application) as client:
        conflict = client.get("/api/probe/conflict")
        assert conflict.status_code == conflict.json()["code"] == 409
        assert conflict.json()["data"] is None

        method = client.post("/api/probe/static/method", headers={"X-Private": "must-not-pass"})
        assert method.status_code == method.json()["code"] == 405
        assert method.headers["allow"] == "GET"
        assert "x-private" not in method.headers

        hidden = client.get("/api/probe/hidden-404")
        assert hidden.status_code == hidden.json()["code"] == 404
        assert hidden.json()["message"] == "资源不存在"
        assert "private" not in hidden.text

        rate_limit = client.get("/api/probe/rate-limit")
        assert rate_limit.status_code == rate_limit.json()["code"] == 429
        assert rate_limit.headers["retry-after"] == "30"
        assert "x-private" not in rate_limit.headers
        assert "private" not in rate_limit.text


@pytest.mark.parametrize("status_code", sorted(API_ERROR_STATUSES))
def test_business_error_statuses_match_the_frozen_http_contract(
    settings: Settings, status_code: int
) -> None:
    with TestClient(_probe_app(settings)) as client:
        response = client.get(f"/api/probe/status/{status_code}")
        assert response.status_code == response.json()["code"] == status_code
        assert response.json()["data"] is None


def test_database_and_unexpected_errors_are_sanitized(settings: Settings) -> None:
    with TestClient(_probe_app(settings), raise_server_exceptions=False) as client:
        assert client.get("/api/probe/integrity").json()["code"] == 409
        busy = client.get("/api/probe/busy")
        assert busy.status_code == busy.json()["code"] == 503
        full = client.get("/api/probe/full")
        assert full.status_code == full.json()["code"] == 507
        database_error = client.get("/api/probe/database-error")
        unexpected = client.get("/api/probe/unexpected")
        for response in (database_error, unexpected):
            assert response.status_code == response.json()["code"] == 500
            assert "private" not in response.text
            assert "credential" not in response.text


def test_page_contract_aliases_bounds_and_empty_page() -> None:
    page = Page[str].from_records([], total=0, page=1, size=10)
    assert page.model_dump(mode="json", by_alias=True) == {
        "records": [],
        "total": 0,
        "totalPages": 0,
        "page": 1,
        "size": 10,
    }
