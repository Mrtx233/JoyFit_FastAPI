"""公共主数据的真实文件SQLite及HTTP验收；论坛公共读取另有专门测试。"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Connection, ExecutionContext, event
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import (
    Action,
    ActionCategory,
    ActivityEvent,
    Course,
    CourseCategory,
    Province,
    Slogan,
    Store,
)

_PREFIX = "/api/index/"
_PAGE_CASES = [
    ("slogans", "sloganId", [2, 5, 9]),
    ("stores", "storeId", [3, 7, 11]),
    ("actions", "actionId", [2, 4, 6, 8, 10, 12, 14]),
    ("courses", "courseId", [2, 6, 10]),
    ("activities", "eventId", [8, 5, 2]),
]
_DICTIONARIES = ["provinces", "action-categories", "course-categories"]
_DETAILS = ["stores/7", "actions/2", "courses/2", "activities/5"]
_PUBLIC_PATHS = [case[0] for case in _PAGE_CASES] + _DICTIONARIES + _DETAILS
_SAFE_FIELDS = {
    "slogans": {"sloganId", "sloganName", "sloganContent", "sloganImageUrl", "status"},
    "provinces": {"provinceId", "provinceName", "centerLng", "centerLat"},
    "stores": {
        "storeId",
        "storeName",
        "storeType",
        "provinceId",
        "provinceName",
        "city",
        "district",
        "address",
        "storePhone",
        "storeImageUrl",
        "storeIntroduction",
        "businessHours",
        "isOperating",
        "storeLng",
        "storeLat",
    },
    "action-categories": {"categoryId", "categoryName", "categoryImageUrl"},
    "actions": {
        "actionId",
        "actionName",
        "categoryId",
        "actionDifficulty",
        "actionImageUrl",
        "actionSteps",
        "attentionPoints",
        "applicableEquipment",
        "applicableStoreType",
    },
    "course-categories": {"categoryId", "categoryName", "categoryUrl", "description", "status"},
    "courses": {
        "courseId",
        "courseName",
        "categoryId",
        "courseDifficulty",
        "durationMinutes",
        "maxParticipants",
        "scheduleInfo",
        "description",
        "status",
    },
    "activities": {
        "eventId",
        "title",
        "eventDate",
        "location",
        "status",
        "description",
        "tags",
        "prize",
        "scale",
        "createdAt",
        "updatedAt",
    },
}


def _seed(settings: Settings) -> None:
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            session.add_all(
                [
                    Province(province_id=9, province_name="合成九省"),
                    Province(
                        province_id=2,
                        province_name="权威二省",
                        center_lng=Decimal("121.123456"),
                        center_lat=Decimal("31.654321"),
                    ),
                    ActionCategory(category_id=9, category_name="合成九动作分类"),
                    ActionCategory(category_id=2, category_name="合成二动作分类"),
                    CourseCategory(category_id=9, category_name="停用课程分类", status=0),
                    CourseCategory(category_id=5, category_name="合成五课程分类", status=1),
                    CourseCategory(category_id=2, category_name="合成二课程分类", status=1),
                ]
            )
            session.flush()
            session.add_all(
                [
                    Slogan(slogan_id=9, slogan_name="九", slogan_content="公开九", status=1),
                    Slogan(slogan_id=4, slogan_name="隐藏", slogan_content="不可公开", status=0),
                    Slogan(slogan_id=2, slogan_name="二", slogan_content="公开二", status=1),
                    Slogan(slogan_id=5, slogan_name="五", slogan_content="公开五", status=1),
                    Store(store_id=11, store_name="合成十一店", store_type=2, province_id=9),
                    Store(
                        store_id=7,
                        store_name="停业合成七店",
                        store_type=2,
                        province_id=2,
                        province_name="错误冗余名称",
                        is_operating=0,
                        store_lng=Decimal("120.123456"),
                        store_lat=Decimal("30.654321"),
                    ),
                    Store(store_id=3, store_name="合成三店", store_type=1, province_id=2),
                ]
            )
            for action_id, name, equipment, category_id, difficulty in [
                (14, "中文深蹲", None, 9, 3),
                (12, "", "", 9, 3),
                (10, r"Back\slash", None, 2, 2),
                (8, "Under_score", None, 2, 1),
                (6, "100% effort", None, 2, 2),
                (4, "Row", "TREADmill", 9, 1),
                (2, "Alpha Press", "Dumbbell", 2, None),
            ]:
                # 动作12是普通字面内容，可证明%、_、反斜线不会变成LIKE通配符。
                session.add(
                    Action(
                        action_id=action_id,
                        action_name=name or "Ordinary",
                        category_id=category_id,
                        action_difficulty=difficulty,
                        applicable_equipment=equipment or None,
                        action_steps="纯文本<script>synthetic</script>" if action_id == 2 else None,
                    )
                )
            session.add_all(
                [
                    Course(
                        course_id=10,
                        course_name="合成十课程",
                        category_id=5,
                        status=1,
                        course_difficulty=2,
                    ),
                    Course(course_id=8, course_name="分类停用的启用课程", category_id=9, status=1),
                    Course(
                        course_id=6,
                        course_name="合成六课程",
                        category_id=2,
                        status=1,
                        course_difficulty=1,
                    ),
                    Course(course_id=4, course_name="停用课程", category_id=2, status=0),
                    Course(
                        course_id=2,
                        course_name="合成二课程",
                        category_id=2,
                        status=1,
                        course_difficulty=None,
                        duration_minutes=45,
                        max_participants=12,
                    ),
                ]
            )
            for event_id, created_at, status in [
                (2, datetime(2026, 1, 1, tzinfo=UTC), "已过期"),
                (8, datetime(2026, 2, 1, tzinfo=UTC), "已取消"),
                (5, datetime(2026, 2, 1, tzinfo=UTC), "开放展示"),
            ]:
                session.add(
                    ActivityEvent(
                        event_id=event_id,
                        title=f"合成活动{event_id}",
                        event_date=date(2026, 1, 2),
                        location="合成展示地点",
                        status=status,
                        description="纯文本活动说明",
                        created_at=created_at,
                        updated_at=created_at,
                    )
                )
    finally:
        engine.dispose()


@pytest.fixture
def public_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    _seed(settings)
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _data(response: Response, status: int = 200) -> Any:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "data", "timestamp"}
    assert body["code"] == status
    assert isinstance(body["message"], str) and body["message"]
    assert body["timestamp"].endswith("Z")
    return body["data"]


def _page(response: Response, *, page: int, size: int, total: int) -> list[dict[str, Any]]:
    data = _data(response)
    assert set(data) == {"records", "total", "totalPages", "page", "size"}
    assert data["page"] == page and data["size"] == size
    assert data["total"] == total and data["totalPages"] == (total + size - 1) // size
    records: list[dict[str, Any]] = data["records"]
    assert len(records) <= size
    return records


@pytest.mark.parametrize(("path", "identifier", "expected"), _PAGE_CASES)
def test_public_lists_have_real_stable_pagination_and_safe_fields(
    public_app: tuple[TestClient, FastAPI], path: str, identifier: str, expected: list[int]
) -> None:
    client, _ = public_app
    seen: list[int] = []
    for page in range(1, (len(expected) + 1) // 2 + 1):
        records = _page(
            client.get(_PREFIX + path, params={"page": page, "size": 2}),
            page=page,
            size=2,
            total=len(expected),
        )
        assert all(set(record) == _SAFE_FIELDS[path] for record in records)
        seen.extend(record[identifier] for record in records)
    assert seen == expected and len(set(seen)) == len(expected)
    complete = _page(
        client.get(_PREFIX + path, params={"page": 1, "size": 200}),
        page=1,
        size=200,
        total=len(expected),
    )
    assert [record[identifier] for record in complete] == expected
    assert (
        _page(
            client.get(_PREFIX + path, params={"page": 10**30, "size": 200}),
            page=10**30,
            size=200,
            total=len(expected),
        )
        == []
    )


@pytest.mark.parametrize("path", _PUBLIC_PATHS)
@pytest.mark.parametrize("authorization", [None, "Bearer invalid.synthetic.token", "Basic invalid"])
def test_every_public_operation_is_anonymous_even_with_malformed_credentials(
    public_app: tuple[TestClient, FastAPI], path: str, authorization: str | None
) -> None:
    client, _ = public_app
    headers = {} if authorization is None else {"Authorization": authorization}
    assert client.get(_PREFIX + path, headers=headers).status_code == 200


def test_expired_but_correctly_signed_bearer_never_hides_public_content(
    public_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = public_app
    yesterday = datetime.now(UTC) - timedelta(days=1)
    token = jwt.encode(
        {
            "sub": "999",
            "userId": 999,
            "authVersion": 1,
            "jti": "00000000-0000-4000-8000-000000000010",
            "iat": int(yesterday.timestamp()),
            "exp": int((yesterday + timedelta(minutes=1)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    for path in _PUBLIC_PATHS:
        assert (
            client.get(_PREFIX + path, headers={"Authorization": "Bearer " + token}).status_code
            == 200
        )


@pytest.mark.parametrize(
    ("path", "identifier", "expected"),
    [
        ("provinces", "provinceId", [2, 9]),
        ("action-categories", "categoryId", [2, 9]),
        ("course-categories", "categoryId", [2, 5]),
    ],
)
def test_small_dictionaries_are_safe_id_sorted_arrays_with_domain_visibility(
    public_app: tuple[TestClient, FastAPI], path: str, identifier: str, expected: list[int]
) -> None:
    client, _ = public_app
    records = _data(client.get(_PREFIX + path))
    assert isinstance(records, list)
    assert [record[identifier] for record in records] == expected
    assert all(set(record) == _SAFE_FIELDS[path] for record in records)
    if path == "action-categories":
        assert all("status" not in record for record in records)
    if path == "course-categories":
        assert all(record["status"] == 1 for record in records)


def test_province_and_store_coordinates_are_json_numbers_with_authoritative_province_names(
    public_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_app
    province = _data(client.get(_PREFIX + "provinces"))[0]
    assert province["centerLng"] == 121.123456 and province["centerLat"] == 31.654321
    assert isinstance(province["centerLng"], float)
    assert isinstance(province["centerLat"], float)
    store = _data(client.get(_PREFIX + "stores/7"))
    assert set(store) == _SAFE_FIELDS["stores"]
    assert store["provinceName"] == "权威二省" and store["isOperating"] == 0
    assert store["storeLng"] == 120.123456 and store["storeLat"] == 30.654321
    assert isinstance(store["storeLng"], float) and isinstance(store["storeLat"], float)
    records = _page(
        client.get(_PREFIX + "stores", params={"provinceId": 2, "storeType": 2}),
        page=1,
        size=10,
        total=1,
    )
    assert records == [store]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"provinceId": "2"}, [3, 7]),
        ({"storeType": "2"}, [7, 11]),
        ({"provinceId": "9", "storeType": "1"}, []),
        ({"provinceId": str(2**63 - 1)}, []),
    ],
)
def test_store_filters_are_composable_without_hiding_closed_stores(
    public_app: tuple[TestClient, FastAPI], params: dict[str, str], expected: list[int]
) -> None:
    client, _ = public_app
    records = _page(
        client.get(_PREFIX + "stores", params=params), page=1, size=10, total=len(expected)
    )
    assert [record["storeId"] for record in records] == expected


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"categoryId": "2"}, [2, 6, 8, 10]),
        ({"actionDifficulty": "1"}, [4, 8]),
        ({"categoryId": "2", "actionDifficulty": "2"}, [6, 10]),
        ({"keyword": "  aLpHa  "}, [2]),
        ({"keyword": "treadMILL"}, [4]),
        ({"keyword": "%"}, [6]),
        ({"keyword": "_"}, [8]),
        ({"keyword": "\\"}, [10]),
        ({"keyword": "深蹲"}, [14]),
        ({"keyword": "' OR 1=1 --"}, []),
        ({"categoryId": "9", "keyword": "Alpha"}, []),
        ({"categoryId": str(2**63 - 1)}, []),
        ({"keyword": "x" * 64}, []),
    ],
)
def test_actions_combine_filters_and_search_literal_names_or_equipment(
    public_app: tuple[TestClient, FastAPI], params: dict[str, str], expected: list[int]
) -> None:
    client, _ = public_app
    records = _page(
        client.get(_PREFIX + "actions", params=params), page=1, size=10, total=len(expected)
    )
    assert [record["actionId"] for record in records] == expected
    assert all("status" not in record for record in records)


def test_action_detail_preserves_plain_text_and_nullable_fields_without_invented_status(
    public_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_app
    action = _data(client.get(_PREFIX + "actions/2"))
    assert set(action) == _SAFE_FIELDS["actions"]
    assert action["actionSteps"] == "纯文本<script>synthetic</script>"
    assert action["actionDifficulty"] is None and action["attentionPoints"] is None
    assert "status" not in action


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, [2, 6, 10]),
        ({"categoryId": "2"}, [2, 6]),
        ({"courseDifficulty": "2"}, [10]),
        ({"categoryId": "2", "courseDifficulty": "1"}, [6]),
        ({"categoryId": "9"}, []),
        ({"categoryId": str(2**63 - 1)}, []),
    ],
)
def test_courses_require_both_course_and_category_enabled_before_filtering(
    public_app: tuple[TestClient, FastAPI], params: dict[str, str], expected: list[int]
) -> None:
    client, _ = public_app
    records = _page(
        client.get(_PREFIX + "courses", params=params), page=1, size=10, total=len(expected)
    )
    assert [record["courseId"] for record in records] == expected
    assert all(record["status"] == 1 and "courseImageUrl" not in record for record in records)


def test_course_detail_uses_safe_schema_and_keeps_real_duration_and_capacity(
    public_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_app
    course = _data(client.get(_PREFIX + "courses/2"))
    assert set(course) == _SAFE_FIELDS["courses"]
    assert course["durationMinutes"] == 45 and course["maxParticipants"] == 12
    assert course["courseDifficulty"] is None


@pytest.mark.parametrize(
    "path",
    [
        "courses/4",
        "courses/8",
        "courses/999",
        "stores/999",
        "actions/999",
        "activities/999",
        "courses/9223372036854775807",
        "stores/9223372036854775807",
        "actions/9223372036854775807",
        "activities/9223372036854775807",
    ],
)
def test_missing_or_hidden_details_return_404_instead_of_partial_public_objects(
    public_app: tuple[TestClient, FastAPI], path: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path), 404)


def test_activities_preserve_all_string_states_and_stable_time_id_order_without_registration(
    public_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_app
    records = _page(client.get(_PREFIX + "activities"), page=1, size=10, total=3)
    assert [(row["eventId"], row["status"]) for row in records] == [
        (8, "已取消"),
        (5, "开放展示"),
        (2, "已过期"),
    ]
    for row in records:
        assert set(row) == _SAFE_FIELDS["activities"]
        assert row["eventDate"] == "2026-01-02"
        assert row["createdAt"].endswith("Z") and row["updatedAt"].endswith("Z")
        assert _data(client.get(_PREFIX + f"activities/{row['eventId']}")) == row
        assert not {"registered", "registrationId", "enrolled", "success"} & row.keys()
    _data(client.post(_PREFIX + "activities/5/register"), 404)


@pytest.mark.parametrize("path", [case[0] for case in _PAGE_CASES])
@pytest.mark.parametrize(
    "query",
    [
        "page=0",
        "page=-1",
        "page=1.0",
        "page=true",
        "page=null",
        "page=",
        "size=0",
        "size=201",
        "size=1.5",
        "size=false",
    ],
)
def test_public_paging_rejects_invalid_numeric_forms_and_bounds(
    public_app: tuple[TestClient, FastAPI], path: str, query: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path + "?" + query), 400)


@pytest.mark.parametrize(
    ("path", "query"),
    [
        ("stores", "provinceId=0"),
        ("stores", "provinceId=9223372036854775808"),
        ("stores", "provinceId=null"),
        ("stores", "provinceId="),
        ("stores", "storeType=3"),
        ("stores", "storeType=true"),
        ("stores", "province_id=2"),
        ("actions", "categoryId=0"),
        ("actions", "categoryId=9223372036854775808"),
        ("actions", "actionDifficulty=0"),
        ("actions", "actionDifficulty=4"),
        ("actions", "actionDifficulty=1.0"),
        ("actions", "action_difficulty=1"),
        ("actions", "keyword="),
        ("actions", "keyword=+++"),
        ("actions", "keyword=" + "x" * 65),
        ("courses", "categoryId=-1"),
        ("courses", "courseDifficulty=4"),
        ("courses", "courseDifficulty=null"),
        ("courses", "course_difficulty=1"),
        ("slogans", "status=0"),
        ("activities", "status=已取消"),
    ],
)
def test_filter_validation_rejects_unknown_or_invalid_values_instead_of_silent_ignoring(
    public_app: tuple[TestClient, FastAPI], path: str, query: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path + "?" + query), 400)


@pytest.mark.parametrize("path", _PUBLIC_PATHS)
def test_unknown_query_and_client_sort_are_rejected_for_every_public_operation(
    public_app: tuple[TestClient, FastAPI], path: str
) -> None:
    client, _ = public_app
    for query in ("unknown=1", "sort=createdAt", "userId=1"):
        _data(client.get(_PREFIX + path + "?" + query), 400)


@pytest.mark.parametrize("path", _DICTIONARIES + _DETAILS)
def test_dictionaries_and_details_do_not_accept_unadvertised_pagination(
    public_app: tuple[TestClient, FastAPI], path: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path, params={"page": 1}), 400)


@pytest.mark.parametrize(
    ("path", "query"),
    [
        ("slogans", "page=1&page=2"),
        ("stores", "provinceId=2&provinceId=9"),
        ("actions", "keyword=Alpha&keyword=Row"),
        ("courses", "size=1&size=2"),
        ("activities", "page=1&page=1"),
    ],
)
def test_repeated_query_keys_are_400_instead_of_ambiguous_last_value_wins(
    public_app: tuple[TestClient, FastAPI], path: str, query: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path + "?" + query), 400)


@pytest.mark.parametrize("path", ["stores", "actions", "courses", "activities"])
@pytest.mark.parametrize("identifier", ["0", "-1", "1.0", "true", "9223372036854775808"])
def test_detail_paths_require_positive_sqlite_integer_identity(
    public_app: tuple[TestClient, FastAPI], path: str, identifier: str
) -> None:
    client, _ = public_app
    _data(client.get(_PREFIX + path + "/" + identifier), 400)


@pytest.mark.parametrize("path", _PUBLIC_PATHS)
def test_public_content_get_does_not_create_an_undocumented_head_operation(
    public_app: tuple[TestClient, FastAPI], path: str
) -> None:
    client, _ = public_app
    response = client.head(_PREFIX + path)
    assert response.status_code == 405 and response.content == b""


@pytest.mark.parametrize("path", [case[0] for case in _PAGE_CASES] + _DICTIONARIES)
def test_public_empty_database_returns_real_empty_page_or_dictionary(
    settings: Settings, path: str
) -> None:
    migrate_database(settings.database_path)
    with TestClient(create_app(settings)) as client:
        if path in _DICTIONARIES:
            assert _data(client.get(_PREFIX + path)) == []
        else:
            assert _page(client.get(_PREFIX + path), page=1, size=10, total=0) == []


@pytest.mark.parametrize(("path", "identifier", "expected"), _PAGE_CASES)
def test_page_queries_apply_count_limit_offset_in_sql_without_business_writes(
    public_app: tuple[TestClient, FastAPI], path: str, identifier: str, expected: list[int]
) -> None:
    client, application = public_app
    captured: list[tuple[str, Any]] = []

    def capture(
        connection: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext,
        executemany: bool,
    ) -> None:
        captured.append((" ".join(statement.upper().split()), parameters))

    event.listen(application.state.engine, "before_cursor_execute", capture)
    try:
        rows = _page(
            client.get(_PREFIX + path, params={"page": 2, "size": 1}),
            page=2,
            size=1,
            total=len(expected),
        )
    finally:
        event.remove(application.state.engine, "before_cursor_execute", capture)
    assert [row[identifier] for row in rows] == expected[1:2]
    assert any("COUNT(" in statement for statement, _ in captured)
    bounded = [
        (statement, params)
        for statement, params in captured
        if " LIMIT " in statement and " OFFSET " in statement
    ]
    assert bounded and any(tuple(parameters)[-2:] == (1, 1) for _, parameters in bounded)
    assert not any(
        statement.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "ALTER", "DROP"))
        for statement, _ in captured
    )


def test_all_public_reads_leave_every_database_table_unchanged(
    public_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = public_app

    def snapshot() -> str:
        with sqlite3.connect(f"file:{settings.database_path}?mode=ro", uri=True) as connection:
            return "\n".join(connection.iterdump())

    before = snapshot()
    for path in _PUBLIC_PATHS:
        assert client.get(_PREFIX + path).status_code == 200
    assert snapshot() == before


def test_openapi_matches_the_public_query_contract_and_real_validation_responses(
    public_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_app
    schema = client.get("/openapi.json").json()
    query_names = {
        "slogans": {"page", "size"},
        "provinces": set(),
        "stores": {"page", "size", "provinceId", "storeType"},
        "action-categories": set(),
        "actions": {"page", "size", "categoryId", "actionDifficulty", "keyword"},
        "course-categories": set(),
        "courses": {"page", "size", "categoryId", "courseDifficulty"},
        "activities": {"page", "size"},
    }
    for path, expected in query_names.items():
        operation = schema["paths"][_PREFIX + path]["get"]
        assert {
            parameter["name"]
            for parameter in operation.get("parameters", [])
            if parameter["in"] == "query"
        } == expected
        assert {"200", "400"}.issubset(operation["responses"])
        assert "422" not in operation["responses"]
        assert "head" not in schema["paths"][_PREFIX + path]
    for path, parameter in [
        ("stores", "storeId"),
        ("actions", "actionId"),
        ("courses", "courseId"),
        ("activities", "eventId"),
    ]:
        operation = schema["paths"][_PREFIX + path + "/{" + parameter + "}"]["get"]
        assert not [row for row in operation.get("parameters", []) if row["in"] == "query"]
        assert {"200", "400", "404"}.issubset(operation["responses"])
        assert "422" not in operation["responses"]
