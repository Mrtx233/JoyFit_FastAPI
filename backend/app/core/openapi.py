"""为 API 操作统一声明 400 envelope，并移除 FastAPI 默认 422。"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.schemas.common import ErrorEnvelope


def install_api_openapi(application: FastAPI) -> None:
    def custom_openapi() -> dict[str, Any]:
        if application.openapi_schema:
            return application.openapi_schema
        schema = get_openapi(
            title=application.title,
            version=application.version,
            openapi_version=application.openapi_version,
            summary=application.summary,
            description=application.description,
            routes=application.routes,
            tags=application.openapi_tags,
            servers=application.servers,
            terms_of_service=application.terms_of_service,
            contact=application.contact,
            license_info=application.license_info,
        )
        error_schema = ErrorEnvelope.model_json_schema(
            mode="serialization",
            by_alias=True,
            ref_template="#/components/schemas/{model}",
        )
        definitions = error_schema.pop("$defs", {})
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        components.update(definitions)
        error_name = error_schema.get("title", "ErrorEnvelope")
        components[error_name] = error_schema
        response_schema = {"$ref": f"#/components/schemas/{error_name}"}

        for path, path_item in schema.get("paths", {}).items():
            if not path.startswith("/api/"):
                continue
            for method, operation in path_item.items():
                if method.lower() not in {"get", "head", "post", "put", "patch", "delete"}:
                    continue
                responses = operation.setdefault("responses", {})
                responses.pop("422", None)
                responses["400"] = {
                    "description": "请求参数无效",
                    "content": {"application/json": {"schema": response_schema}},
                }
        application.openapi_schema = schema
        return schema

    application.openapi = custom_openapi  # type: ignore[method-assign]
