"""八类主数据40操作：正式文件SQLite、真实字段和安全授权/引用边界。"""

import io
import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.api.admin_content import router
from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import (
    Action,
    ActionCategory,
    ActionFavorite,
    ActivityEvent,
    Course,
    CourseCategory,
    CourseFavorite,
    Province,
    Slogan,
    Store,
    StoreCourseSchedule,
    User,
    UserStore,
)
from app.models.base import SHANGHAI
from tests.test_manager import _data, _replace_grants
from tests.test_scheduling_concurrency import _token

_RESOURCES: dict[str, tuple[str, dict[str, Any], str]] = {
    "slogans": ("sloganId", {"sloganName": "合成标语", "sloganContent": "合成内容"}, "sloganName"),
    "activities": (
        "eventId",
        {
            "title": "合成活动",
            "eventDate": "2035-01-01",
            "location": "合成地点",
            "status": "计划",
            "description": "合成说明",
        },
        "title",
    ),
    "store-provinces": ("provinceId", {"provinceName": "合成省份"}, "provinceName"),
    "stores": ("storeId", {"storeName": "合成门店", "storeType": 1, "provinceId": 1}, "storeName"),
    "action-categories": ("categoryId", {"categoryName": "合成动作分类"}, "categoryName"),
    "actions": ("actionId", {"actionName": "合成动作", "categoryId": 1}, "actionName"),
    "course-categories": ("categoryId", {"categoryName": "合成课程分类"}, "categoryName"),
    "courses": ("courseId", {"courseName": "合成课程", "categoryId": 1}, "courseName"),
}


def _headers(settings: Settings, user_id: int = 1) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


@pytest.fixture
def content_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as session, session.begin():
        session.add_all(
            User(
                user_id=uid,
                role_id=uid,
                username=f"ContentActor{uid}",
                password="合成不可登录密码散列",
                status=1,
                auth_version=1,
            )
            for uid in (1, 2, 3, 4)
        )
        session.add(Province(province_id=1, province_name="权威省份"))
        session.add(ActionCategory(category_id=1, category_name="现有动作分类"))
        session.add(CourseCategory(category_id=1, category_name="现有课程分类", status=1))
        session.flush()
        session.add(
            Store(
                store_id=1,
                store_name="现有门店",
                store_type=1,
                province_id=1,
                province_name="陈旧省名",
            )
        )
        session.add(Action(action_id=1, action_name="现有动作", category_id=1))
        session.add(
            Course(
                course_id=1, course_name="现有课程", category_id=1, duration_minutes=120, status=1
            )
        )
        session.add(Slogan(slogan_id=1, slogan_name="现有标语", slogan_content="内容", status=1))
        session.add(
            ActivityEvent(
                event_id=1,
                title="现有活动",
                event_date=datetime(2035, 1, 1).date(),
                location="地点",
                status="计划",
                description="说明",
            )
        )
    engine.dispose()
    application = create_app(settings)
    if "/api/admin/slogans" not in application.openapi()["paths"]:
        application.include_router(router)
        application.openapi_schema = None
    with TestClient(application) as client:
        yield client, application


@pytest.mark.parametrize("resource", _RESOURCES)
def test_each_resource_has_real_create_read_update_delete_and_null_semantics(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str
) -> None:
    client, _ = content_app
    identifier, values, text_field = _RESOURCES[resource]
    base = f"/api/admin/{resource}"
    created = _data(client.post(base, headers=_headers(settings), json=values))
    resource_id = created[identifier]
    assert resource_id > 1
    assert all(created[key] == value for key, value in values.items())
    path = f"{base}/{resource_id}"
    assert _data(client.get(path, headers=_headers(settings))) == created
    changed = _data(client.patch(path, headers=_headers(settings), json={text_field: "  已修改  "}))
    assert changed[text_field] == "已修改"
    for key in values.keys() - {text_field}:
        assert changed[key] == created[key]
    _data(client.delete(path, headers=_headers(settings)))
    _data(client.get(path, headers=_headers(settings)), 404)
    _data(client.patch(path, headers=_headers(settings), json={text_field: "不存在"}), 404)
    _data(client.delete(path, headers=_headers(settings)), 404)


@pytest.mark.parametrize("resource", _RESOURCES)
@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_all_master_data_operations_require_authentication(
    content_app: tuple[TestClient, FastAPI], resource: str, method: str
) -> None:
    client, _ = content_app
    path = f"/api/admin/{resource}" + ("/1" if method in {"PATCH", "DELETE"} else "")
    payload = _RESOURCES[resource][1] if method in {"POST", "PATCH"} else None
    _data(client.request(method, path, json=payload), 401)


@pytest.mark.parametrize("resource", _RESOURCES)
@pytest.mark.parametrize("uid", [2, 3, 4])
def test_admin_misgranted_permissions_do_not_escape_role_partition(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str, uid: int
) -> None:
    client, application = content_app
    _replace_grants(application, uid, {"admin:select", "admin:content:create"})
    base = f"/api/admin/{resource}"
    _data(client.get(base, headers=_headers(settings, uid)), 403)
    _data(client.post(base, headers=_headers(settings, uid), json=_RESOURCES[resource][1]), 403)


@pytest.mark.parametrize("resource", _RESOURCES)
@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_write_permissions_are_exact_and_do_not_require_select(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str, operation: str
) -> None:
    client, application = content_app
    base = f"/api/admin/{resource}"
    created = _data(client.post(base, headers=_headers(settings), json=_RESOURCES[resource][1]))
    identifier, _, text_field = _RESOURCES[resource]
    path = f"{base}/{created[identifier]}"
    _replace_grants(application, 1, {f"admin:content:{operation}"})
    if operation == "create":
        _data(client.post(base, headers=_headers(settings), json=_RESOURCES[resource][1]))
    elif operation == "update":
        _data(client.patch(path, headers=_headers(settings), json={text_field: "精确授权"}))
    else:
        _data(client.delete(path, headers=_headers(settings)))
    _data(client.get(base, headers=_headers(settings)), 403)
    _replace_grants(application, 1, {"admin:select"})
    if operation == "create":
        response = client.post(base, headers=_headers(settings), json=_RESOURCES[resource][1])
    elif operation == "update":
        response = client.patch(path, headers=_headers(settings), json={text_field: "无权更新"})
    else:
        response = client.delete(path, headers=_headers(settings))
    _data(response, 403)


@pytest.mark.parametrize("resource", _RESOURCES)
def test_lists_use_sql_pagination_stable_order_and_strict_queries(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str
) -> None:
    client, application = content_app
    identifier, values, _ = _RESOURCES[resource]
    base = f"/api/admin/{resource}"
    _data(client.post(base, headers=_headers(settings), json=values))
    statements: list[str] = []

    def capture(
        connection: Any, cursor: Any, sql: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        statements.append(sql)

    event.listen(application.state.engine, "before_cursor_execute", capture)
    try:
        page = _data(client.get(base, headers=_headers(settings), params={"page": 2, "size": 1}))
    finally:
        event.remove(application.state.engine, "before_cursor_execute", capture)
    assert page["total"] == 2 and page["totalPages"] == 2
    assert len(page["records"]) == 1
    ascending = resource in {"store-provinces", "stores", "action-categories", "course-categories"}
    assert page["records"][0][identifier] == (2 if ascending else 1)
    assert any("LIMIT" in sql and "OFFSET" in sql for sql in statements)
    assert any("count(" in sql.lower() for sql in statements)
    assert not any(sql.startswith(("UPDATE", "INSERT", "DELETE")) for sql in statements)
    assert (
        _data(client.get(base, headers=_headers(settings), params={"page": 10**50}))["records"]
        == []
    )
    for params in ({"size": 201}, {"page": "1.0"}, {"size": 0}, {"unexpected": 1}):
        _data(client.get(base, headers=_headers(settings), params=params), 400)
    _data(client.get(base, headers=_headers(settings), params=[("size", 1), ("size", 2)]), 400)
    _data(client.get(base + "/1", headers=_headers(settings), params={"page": 1}), 400)
    _data(client.request("GET", base, headers=_headers(settings), json={"x": 1}), 400)


@pytest.mark.parametrize("resource", _RESOURCES)
@pytest.mark.parametrize(
    "invalid", [{}, {"createdAt": "2035-01-01T00:00:00Z"}, {"unexpected": None}]
)
def test_patch_rejects_empty_readonly_or_unknown_fields(
    content_app: tuple[TestClient, FastAPI],
    settings: Settings,
    resource: str,
    invalid: dict[str, Any],
) -> None:
    client, _ = content_app
    path = f"/api/admin/{resource}/1"
    before = _data(client.get(path, headers=_headers(settings)))
    _data(client.patch(path, headers=_headers(settings), json=invalid), 400)
    assert _data(client.get(path, headers=_headers(settings))) == before


@pytest.mark.parametrize(
    ("resource", "patch"),
    [
        ("slogans", {"sloganContent": "x" * 256}),
        ("slogans", {"sloganName": " "}),
        ("slogans", {"status": True}),
        ("slogans", {"status": "1"}),
        ("activities", {"status": 1}),
        ("activities", {"status": " "}),
        ("activities", {"eventDate": "2035-1-1"}),
        ("activities", {"eventDate": "2035-02-30"}),
        ("activities", {"eventDate": "2035-01-01T08:00:00+08:00"}),
        ("store-provinces", {"centerLng": 121}),
        ("store-provinces", {"centerLng": "121", "centerLat": 31}),
        ("store-provinces", {"centerLng": 121.1234567, "centerLat": 31}),
        ("store-provinces", {"centerLng": 181, "centerLat": 31}),
        ("stores", {"provinceName": "不可信派生"}),
        ("stores", {"provinceId": None}),
        ("stores", {"storeType": True}),
        ("stores", {"storeType": 3}),
        ("stores", {"storeLng": None}),
        ("stores", {"storeLng": None, "storeLat": 31}),
        ("stores", {"isOperating": "1"}),
        ("action-categories", {"status": 0}),
        ("actions", {"status": 0}),
        ("actions", {"actionDifficulty": 4}),
        ("actions", {"categoryId": "1"}),
        ("actions", {"actionSteps": "x" * 20001}),
        ("actions", {"applicableStoreType": False}),
        ("course-categories", {"description": "x" * 501}),
        ("courses", {"courseImageUrl": "https://example.test/image.png"}),
        ("courses", {"durationMinutes": 0}),
        ("courses", {"durationMinutes": 10001}),
        ("courses", {"durationMinutes": 120.5}),
        ("courses", {"durationMinutes": "120"}),
        ("courses", {"maxParticipants": True}),
        ("courses", {"courseName": None}),
        ("courses", {"category_id": 1}),
        ("courses", {"description": "a\x00b"}),
    ],
)
def test_field_specific_inputs_reject_invalid_values_atomically(
    content_app: tuple[TestClient, FastAPI],
    settings: Settings,
    resource: str,
    patch: dict[str, Any],
) -> None:
    client, _ = content_app
    path = f"/api/admin/{resource}/1"
    before = _data(client.get(path, headers=_headers(settings)))
    _data(client.patch(path, headers=_headers(settings), json=patch), 400)
    assert _data(client.get(path, headers=_headers(settings))) == before


@pytest.mark.parametrize(
    ("resource", "field"),
    [
        ("slogans", "sloganImageUrl"),
        ("action-categories", "categoryImageUrl"),
        ("actions", "actionImageUrl"),
        ("stores", "storeImageUrl"),
        ("course-categories", "categoryUrl"),
    ],
)
def test_images_allow_explicit_external_string_clear_and_reject_unowned_or_unsafe_local_binding(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str, field: str
) -> None:
    client, _ = content_app
    path = f"/api/admin/{resource}/1"
    external = "https://example.test/explicit-image.png"
    assert (
        _data(client.patch(path, headers=_headers(settings), json={field: external}))[field]
        == external
    )
    assert _data(client.patch(path, headers=_headers(settings), json={field: None}))[field] is None
    _data(
        client.patch(path, headers=_headers(settings), json={field: "/uploads/avatar/unowned.png"}),
        403,
    )
    for value in (
        "javascript:alert(1)",
        "/avatar/a.png",
        "/uploads/avatar/../x.png",
        "file:///a.png",
    ):
        _data(client.patch(path, headers=_headers(settings), json={field: value}), 400)


def test_province_rename_and_store_change_synchronize_redundancy_and_use_authoritative_projection(
    content_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = content_app
    headers = _headers(settings)
    assert _data(client.get("/api/admin/stores/1", headers=headers))["provinceName"] == "权威省份"
    _data(
        client.patch(
            "/api/admin/store-provinces/1",
            headers=headers,
            json={"provinceName": "新权威省", "centerLng": 121.123456, "centerLat": 31.654321},
        )
    )
    with Session(application.state.engine) as session:
        store = session.get(Store, 1)
        assert store is not None and store.province_name == "新权威省"
    assert _data(client.get("/api/admin/stores/1", headers=headers))["provinceName"] == "新权威省"
    province = _data(
        client.post("/api/admin/store-provinces", headers=headers, json={"provinceName": "转入省"})
    )
    store = _data(
        client.patch(
            "/api/admin/stores/1",
            headers=headers,
            json={"provinceId": province["provinceId"], "city": None},
        )
    )
    assert store["provinceName"] == "转入省" and store["city"] is None
    with Session(application.state.engine) as session:
        row = session.get(Store, 1)
        assert row is not None and row.province_name == "转入省"


@pytest.mark.parametrize("resource", ["stores", "actions", "courses"])
def test_associations_are_real_and_missing_reference_is_rejected(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str
) -> None:
    client, _ = content_app
    field = "provinceId" if resource == "stores" else "categoryId"
    _data(
        client.patch(f"/api/admin/{resource}/1", headers=_headers(settings), json={field: 999}), 404
    )


@pytest.mark.parametrize(
    "resource",
    ["store-provinces", "action-categories", "course-categories", "stores", "actions", "courses"],
)
def test_real_foreign_keys_protect_referenced_resource_and_history(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str
) -> None:
    client, application = content_app
    with Session(application.state.engine) as session, session.begin():
        session.add(UserStore(user_id=3, role_id=3, store_id=1))
        session.add(ActionFavorite(user_id=3, action_id=1))
        session.add(CourseFavorite(user_id=3, course_id=1))
    _data(client.delete(f"/api/admin/{resource}/1", headers=_headers(settings)), 409)
    _data(client.get(f"/api/admin/{resource}/1", headers=_headers(settings)))
    with Session(application.state.engine) as session:
        assert len(list(session.scalars(select(UserStore)))) == 1
        assert len(list(session.scalars(select(ActionFavorite)))) == 1
        assert len(list(session.scalars(select(CourseFavorite)))) == 1


def test_all_filter_shapes_and_nullable_values_match_stored_data(
    content_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = content_app
    headers = _headers(settings)
    for resource, patch, query in (
        ("slogans", {"status": 0}, {"status": "0"}),
        ("activities", {"status": "取消展示"}, {"status": "取消展示"}),
        (
            "stores",
            {"isOperating": 0, "storeType": 2},
            {"isOperating": "0", "storeType": "2", "provinceId": "1"},
        ),
        ("actions", {"actionDifficulty": 3}, {"actionDifficulty": "3", "categoryId": "1"}),
        ("course-categories", {"status": 0}, {"status": "0"}),
        (
            "courses",
            {"status": 0, "courseDifficulty": 2},
            {"status": "0", "courseDifficulty": "2", "categoryId": "1"},
        ),
    ):
        _data(client.patch(f"/api/admin/{resource}/1", headers=headers, json=patch))
        assert (
            _data(client.get(f"/api/admin/{resource}", headers=headers, params=query))["total"] == 1
        )
    for resource, field in (
        ("actions", "actionSteps"),
        ("courses", "durationMinutes"),
        ("courses", "scheduleInfo"),
        ("course-categories", "description"),
    ):
        result = _data(
            client.patch(f"/api/admin/{resource}/1", headers=headers, json={field: None})
        )
        assert result[field] is None


def test_future_schedule_guards_are_applied_through_admin_content_http(
    content_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = content_app
    start = datetime(2035, 1, 1, 8, tzinfo=SHANGHAI)
    with Session(application.state.engine) as session, session.begin():
        session.add(
            StoreCourseSchedule(
                store_id=1,
                course_id=1,
                course_date=start.date(),
                start_time=start,
                end_time=start + timedelta(minutes=120),
                duration_minutes=120,
                classroom_name="合成教室",
                status=1,
            )
        )
        session.add(CourseCategory(category_id=2, category_name="停用分类", status=0))
    headers = _headers(settings)
    for path, payload in (
        ("courses/1", {"status": 0}),
        ("courses/1", {"categoryId": 2}),
        ("course-categories/1", {"status": 0}),
    ):
        _data(client.patch(f"/api/admin/{path}", headers=headers, json=payload), 409)
    _data(client.patch("/api/admin/courses/1", headers=headers, json={"durationMinutes": 90}))
    with Session(application.state.engine) as session:
        schedule = session.scalar(select(StoreCourseSchedule))
        assert schedule is not None and schedule.duration_minutes == 90
        assert schedule.end_time - schedule.start_time == timedelta(minutes=90)


def test_openapi_registers_all_40_specific_operations_and_real_input_output_models(
    content_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = content_app
    schema = client.get("/openapi.json").json()
    count = 0
    for resource, (identifier, _, _) in _RESOURCES.items():
        base = f"/api/admin/{resource}"
        detail = base + "/{" + identifier + "}"
        assert set(schema["paths"][base]) == {"get", "post"}
        assert set(schema["paths"][detail]) == {"get", "patch", "delete"}
        for path in (base, detail):
            for operation in schema["paths"][path].values():
                count += 1
                assert "400" in operation["responses"] and "422" not in operation["responses"]
                assert "401" in operation["responses"] and "403" in operation["responses"]
        body = schema["paths"][base]["post"]["requestBody"]["content"]["application/json"]["schema"]
        assert body["$ref"].endswith("Create")
        patch = schema["paths"][detail]["patch"]["requestBody"]["content"]["application/json"][
            "schema"
        ]
        assert patch["$ref"].endswith("Patch")
    assert count == 40
    components = schema["components"]["schemas"]
    assert "status" not in components["ActionCreate"]["properties"]
    assert "status" not in components["ActionCategoryPatch"]["properties"]
    assert components["ActivityCreate"]["properties"]["status"]["type"] == "string"
    assert components["StoreCreate"]["additionalProperties"] is False


def test_actual_openapi_patch_omission_has_no_placeholder_defaults(
    content_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = content_app
    schema = client.get("/openapi.json").json()
    components = schema["components"]["schemas"]
    for resource, (identifier, _, _) in _RESOURCES.items():
        path = f"/api/admin/{resource}/{{{identifier}}}"
        reference = schema["paths"][path]["patch"]["requestBody"]["content"]["application/json"][
            "schema"
        ]["$ref"]
        patch = components[reference.rsplit("/", 1)[-1]]
        assert not patch.get("required", [])
        assert patch["additionalProperties"] is False
        assert all("default" not in field for field in patch["properties"].values())
    # 创建仍具有真实默认；PATCH省略、null与非空字段约束均保留。
    assert components["CourseCreate"]["properties"]["status"]["default"] == 1
    assert components["SloganPatch"]["properties"]["sloganName"]["minLength"] == 1
    assert {"type": "null"} in components["CoursePatch"]["properties"]["durationMinutes"]["anyOf"]
    assert components["ActivityPatch"]["properties"]["eventDate"]["format"] == "date"


@pytest.mark.parametrize(
    ("resource", "query"),
    [
        ("slogans", {"status": "all"}),
        ("slogans", {"status": "true"}),
        ("slogans", {"status": "2"}),
        ("activities", {"status": " "}),
        ("activities", {"status": "x" * 33}),
        ("stores", {"isOperating": "true"}),
        ("stores", {"storeType": "3"}),
        ("stores", {"provinceId": "1.0"}),
        ("actions", {"actionDifficulty": "4"}),
        ("actions", {"status": "1"}),
        ("action-categories", {"status": "1"}),
        ("course-categories", {"status": "all"}),
        ("courses", {"courseDifficulty": "1.0"}),
        ("courses", {"categoryId": "-1"}),
        ("courses", {"keyword": "不接受隐含查询字段"}),
    ],
)
def test_resource_specific_query_filters_reject_invalid_values(
    content_app: tuple[TestClient, FastAPI],
    settings: Settings,
    resource: str,
    query: dict[str, str],
) -> None:
    client, _ = content_app
    _data(client.get(f"/api/admin/{resource}", headers=_headers(settings), params=query), 400)


@pytest.mark.parametrize(
    ("resource", "field"),
    [
        ("activities", "description"),
        ("stores", "storeIntroduction"),
        ("actions", "actionSteps"),
        ("actions", "attentionPoints"),
        ("courses", "description"),
        ("courses", "scheduleInfo"),
    ],
)
def test_text_byte_limit_and_invalid_unicode_are_enforced_before_database_write(
    content_app: tuple[TestClient, FastAPI], settings: Settings, resource: str, field: str
) -> None:
    client, _ = content_app
    path = f"/api/admin/{resource}/1"
    for value in ("\U0001f600" * 17000, "\ud800"):
        response = client.patch(
            path,
            headers={**_headers(settings), "Content-Type": "application/json"},
            content=json.dumps({field: value}, ensure_ascii=True),
        )
        _data(response, 400)


def test_local_images_bind_actual_actor_uploads_reject_others_and_report_missing_files(
    content_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = content_app
    stream = io.BytesIO()
    Image.new("RGB", (3, 2), "blue").save(stream, format="PNG")
    own = _data(
        client.post(
            "/api/uploads/images",
            headers=_headers(settings),
            files={"file": ("own.png", stream.getvalue(), "image/png")},
        )
    )
    other = _data(
        client.post(
            "/api/uploads/images",
            headers=_headers(settings, 2),
            files={"file": ("other.png", stream.getvalue(), "image/png")},
        )
    )
    for resource, field in (
        ("slogans", "sloganImageUrl"),
        ("stores", "storeImageUrl"),
        ("action-categories", "categoryImageUrl"),
        ("actions", "actionImageUrl"),
        ("course-categories", "categoryUrl"),
    ):
        path = f"/api/admin/{resource}/1"
        result = _data(client.patch(path, headers=_headers(settings), json={field: own["url"]}))
        assert result[field] == own["url"]
        _data(client.patch(path, headers=_headers(settings), json={field: other["url"]}), 403)
    (settings.avatar_dir / own["imageId"]).unlink()
    _data(
        client.patch(
            "/api/admin/slogans/1", headers=_headers(settings), json={"sloganImageUrl": own["url"]}
        ),
        404,
    )
