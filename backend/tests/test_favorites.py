"""本人收藏真实SQLite/HTTP验收：安全分页、精确权限与目标状态幂等。"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import (
    Action,
    ActionCategory,
    ActionFavorite,
    Course,
    CourseCategory,
    CourseFavorite,
    Permission,
    RolePermission,
    User,
    UserProfile,
)

BASE = "/api/me/"
CREATED = datetime(2026, 11, 1, 3, 4, 5, 123456, tzinfo=UTC)
KINDS = ["action", "course"]
READ_PATHS = [
    "action-favorites",
    "action-favorites/status?ids=1,4",
    "course-favorites",
    "course-favorites/status?ids=1,4",
]
OPERATIONS = [
    ("GET", "action-favorites"),
    ("GET", "action-favorites/status?ids=1,4"),
    ("PUT", "action-favorites/1"),
    ("DELETE", "action-favorites/1"),
    ("GET", "course-favorites"),
    ("GET", "course-favorites/status?ids=1,4"),
    ("PUT", "course-favorites/1"),
    ("DELETE", "course-favorites/1"),
]
ACTION_FIELDS = {
    "actionId",
    "actionName",
    "categoryId",
    "actionDifficulty",
    "actionImageUrl",
    "actionSteps",
    "attentionPoints",
    "applicableEquipment",
    "applicableStoreType",
}
COURSE_FIELDS = {
    "courseId",
    "courseName",
    "categoryId",
    "courseDifficulty",
    "durationMinutes",
    "maxParticipants",
    "scheduleInfo",
    "description",
    "status",
}


@pytest.fixture
def favorite_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as session, session.begin():
        session.add_all(
            User(
                user_id=user_id,
                role_id=role_id,
                username=f"SyntheticFavorite{user_id}",
                password="合成收藏夹具不可登录散列",
                phone=f"1380000000{user_id}",
                status=1,
                auth_version=1,
            )
            for user_id, role_id in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 3))
        )
        session.add(ActionCategory(category_id=1, category_name="合成动作分类"))
        session.add_all(
            [
                CourseCategory(category_id=1, category_name="启用合成分类", status=1),
                CourseCategory(category_id=2, category_name="停用合成分类", status=0),
            ]
        )
        session.flush()
        session.add(UserProfile(user_id=3, intro="完整私人档案不能进入收藏响应"))
        session.add_all(
            Action(
                action_id=identifier,
                category_id=1,
                action_name=f"合成动作{identifier}",
                action_steps="<script>纯文本动作说明</script>" if identifier == 1 else None,
            )
            for identifier in range(1, 6)
        )
        session.add_all(
            Course(
                course_id=identifier,
                category_id=2 if identifier == 3 else 1,
                course_name=f"合成课程{identifier}",
                status=0 if identifier == 2 else 1,
                duration_minutes=45 if identifier == 1 else None,
                max_participants=12 if identifier == 1 else None,
                description="纯文本课程说明" if identifier == 1 else None,
            )
            for identifier in range(1, 6)
        )
        session.flush()
        for model, target in ((ActionFavorite, "action_id"), (CourseFavorite, "course_id")):
            for favorite_id, target_id in ((1, 1), (5, 2), (9, 3)):
                session.add(
                    model(
                        favorite_id=favorite_id,
                        user_id=3,
                        created_at=CREATED - timedelta(days=favorite_id),
                        **{target: target_id},
                    )
                )
            session.add(model(favorite_id=20, user_id=5, created_at=CREATED, **{target: 4}))
    engine.dispose()
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _headers(settings: Settings, user_id: int = 3, *, expired: bool = False) -> dict[str, str]:
    issued = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2 if expired else 0)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid.uuid4()),
            "iat": int(issued.timestamp()),
            "exp": int((issued + timedelta(hours=1)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return {"Authorization": "Bearer " + token}


def _data(response: Response, status: int = 200) -> Any:
    assert response.status_code == response.json()["code"] == status
    assert set(response.json()) == {"code", "message", "data", "timestamp"}
    assert response.json()["timestamp"].endswith("Z")
    for marker in (
        "password",
        "authVersion",
        "usernameKey",
        "1380000000",
        "合成收藏夹具不可登录散列",
        "完整私人档案不能进入收藏响应",
    ):
        assert marker not in response.text
    return response.json()["data"]


def _grants(application: FastAPI, role_id: int, codes: set[str]) -> None:
    with Session(application.state.engine) as session, session.begin():
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        ids = list(
            session.scalars(select(Permission.id).where(Permission.permission_code.in_(codes)))
        )
        assert len(ids) == len(codes)
        session.add_all(RolePermission(role_id=role_id, permission_id=value) for value in ids)


@pytest.mark.parametrize("kind", KINDS)
def test_lists_have_safe_joined_targets_and_favorite_id_desc_database_pagination(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, _ = favorite_app
    headers = _headers(settings)
    records: list[dict[str, Any]] = []
    for page in (1, 2):
        data = _data(
            client.get(
                BASE + kind + "-favorites", params={"page": page, "size": 2}, headers=headers
            )
        )
        assert (data["total"], data["totalPages"], data["page"], data["size"]) == (3, 2, page, 2)
        records.extend(data["records"])
    assert [row["favoriteId"] for row in records] == [9, 5, 1]
    assert [row[kind + "Id"] for row in records] == [3, 2, 1]
    for record in records:
        assert set(record) == {"favoriteId", "userId", kind + "Id", "createdAt", kind}
        assert record["userId"] == 3 and record["createdAt"].endswith("Z")
        assert record[kind][kind + "Id"] == record[kind + "Id"]
        assert set(record[kind]) == (ACTION_FIELDS if kind == "action" else COURSE_FIELDS)
    if kind == "course":
        assert records[1]["course"]["status"] == 0
        assert records[0]["course"]["categoryId"] == 2
        assert records[-1]["course"]["durationMinutes"] == 45
    else:
        assert records[-1]["action"]["actionSteps"] == "<script>纯文本动作说明</script>"
    empty = _data(
        client.get(
            BASE + kind + "-favorites", params={"page": 10**40, "size": 200}, headers=headers
        )
    )
    assert empty == {"records": [], "total": 3, "totalPages": 1, "page": 10**40, "size": 200}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("user_id", [1, 2, 4, 5])
def test_collections_are_only_current_user_and_never_return_another_persons_relations(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str, user_id: int
) -> None:
    client, _ = favorite_app
    data = _data(client.get(BASE + kind + "-favorites", headers=_headers(settings, user_id)))
    assert data["page"] == 1 and data["size"] == 10
    assert data["total"] == (1 if user_id == 5 else 0)
    assert all(record["userId"] == user_id for record in data["records"])


@pytest.mark.parametrize(("method", "path"), OPERATIONS)
@pytest.mark.parametrize("credential", ["anonymous", "malformed", "expired"])
def test_all_eight_operations_require_a_valid_session(
    favorite_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    credential: str,
) -> None:
    client, _ = favorite_app
    headers = (
        {}
        if credential == "anonymous"
        else (
            {"Authorization": "Bearer malformed.synthetic"}
            if credential == "malformed"
            else _headers(settings, expired=True)
        )
    )
    _data(client.request(method, BASE + path, headers=headers), 401)


@pytest.mark.parametrize(
    ("user_id", "role_id", "grant", "expected"),
    [
        (1, 1, "profile:all", 200),
        (1, 1, "admin:select", 403),
        (1, 1, "manager:select", 403),
        (2, 2, "manager:select", 200),
        (2, 2, "member:select", 403),
        (3, 3, "member:select", 200),
        (3, 3, "manager:select", 403),
        (4, 4, "member:select", 200),
        (4, 4, "manager:select", 403),
        (4, 4, "profile:all", 200),
    ],
)
def test_real_read_endpoints_follow_exact_role_aware_legacy_permission_union(
    favorite_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    grant: str,
    expected: int,
) -> None:
    client, application = favorite_app
    _grants(application, role_id, {grant})
    for path in READ_PATHS:
        _data(client.get(BASE + path, headers=_headers(settings, user_id)), expected)


@pytest.mark.parametrize(("user_id", "role_id"), [(1, 1), (2, 2), (3, 3), (4, 4)])
def test_favorite_write_grant_works_without_read_grant_and_read_does_not_imply_write(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int, role_id: int
) -> None:
    client, application = favorite_app
    headers = _headers(settings, user_id)
    _grants(application, role_id, {"profile:favorite:write"})
    for kind in KINDS:
        path = BASE + kind + "-favorites"
        _data(client.get(path, headers=headers), 403)
        _data(client.get(path + "/status?ids=4", headers=headers), 403)
        assert _data(client.put(path + "/4", headers=headers)) == {
            kind + "Id": 4,
            "favorited": True,
        }
        assert _data(client.delete(path + "/4", headers=headers)) == {
            kind + "Id": 4,
            "favorited": False,
        }
    _grants(application, role_id, {"profile:all"})
    for kind in KINDS:
        path = BASE + kind + "-favorites"
        _data(client.get(path, headers=headers))
        _data(client.put(path + "/4", headers=headers), 403)
        _data(client.delete(path + "/1", headers=headers), 403)


@pytest.mark.parametrize("kind", KINDS)
def test_status_is_bounded_order_preserving_and_only_reports_current_relation(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, _ = favorite_app
    path = BASE + kind + "-favorites/status"
    headers = _headers(settings)
    assert _data(
        client.get(path, params={"ids": "3,4,9223372036854775807,1,2"}, headers=headers)
    ) == {
        "records": [
            {kind + "Id": value, "favorited": value in {1, 2, 3}}
            for value in [3, 4, 2**63 - 1, 1, 2]
        ]
    }
    ids = list(range(100, 300))
    records = _data(client.get(path, params={"ids": ",".join(map(str, ids))}, headers=headers))[
        "records"
    ]
    assert records == [{kind + "Id": value, "favorited": False} for value in ids]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "ids",
    [
        None,
        "",
        "0",
        "-1",
        "1.0",
        "true",
        "null",
        "1,1",
        "1,01",
        "1,",
        ",1",
        "1,,2",
        "1, 2",
        "１",
        "9223372036854775808",
        ",".join(map(str, range(1, 202))),
    ],
)
def test_status_rejects_missing_duplicate_out_of_bounds_or_non_decimal_ids(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str, ids: str | None
) -> None:
    client, _ = favorite_app
    params = {} if ids is None else {"ids": ids}
    _data(
        client.get(BASE + kind + "-favorites/status", params=params, headers=_headers(settings)),
        400,
    )


@pytest.mark.parametrize("kind", KINDS)
def test_put_is_idempotent_preserves_existing_relation_identity_time_and_does_not_touch_others(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, application = favorite_app
    path = BASE + kind + "-favorites/"
    headers = _headers(settings)
    model = ActionFavorite if kind == "action" else CourseFavorite
    with Session(application.state.engine) as session:
        before = session.get(model, 1)
        assert isinstance(before, ActionFavorite | CourseFavorite)
        original = (before.favorite_id, before.created_at)
    for target in (1, 1, 4, 4):
        assert _data(client.put(path + str(target), headers=headers)) == {
            kind + "Id": target,
            "favorited": True,
        }
    with Session(application.state.engine) as session:
        existing = session.get(model, 1)
        assert isinstance(existing, ActionFavorite | CourseFavorite)
        assert (existing.favorite_id, existing.created_at) == original
        own = list(session.scalars(select(model).where(model.user_id == 3)))
        assert len(own) == 4
        assert len([row for row in own if getattr(row, kind + "_id") == 4]) == 1
        other = session.get(model, 20)
        assert isinstance(other, ActionFavorite | CourseFavorite) and other.user_id == 5


@pytest.mark.parametrize("kind", KINDS)
def test_delete_is_idempotent_for_existing_missing_or_unknown_targets_and_cannot_delete_others(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, application = favorite_app
    path = BASE + kind + "-favorites/"
    headers = _headers(settings)
    for identifier in (1, 1, 4, 9999, 2**63 - 1):
        assert _data(client.delete(path + str(identifier), headers=headers)) == {
            kind + "Id": identifier,
            "favorited": False,
        }
    model = ActionFavorite if kind == "action" else CourseFavorite
    with Session(application.state.engine) as session:
        assert session.get(model, 1) is None
        other = session.get(model, 20)
        assert isinstance(other, ActionFavorite | CourseFavorite) and other.user_id == 5
        assert (
            session.scalar(select(func.count()).select_from(model).where(model.user_id == 3)) == 2
        )


@pytest.mark.parametrize("kind", KINDS)
def test_put_unknown_target_is_404_without_creating_a_relation(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, application = favorite_app
    _data(client.put(BASE + kind + "-favorites/9999", headers=_headers(settings)), 404)
    model = ActionFavorite if kind == "action" else CourseFavorite
    with Session(application.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(model)) == 4


@pytest.mark.parametrize("course_id", [2, 3])
def test_put_disabled_course_or_category_conflicts_even_if_relationship_already_exists(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, course_id: int
) -> None:
    client, application = favorite_app
    headers = _headers(settings)
    _data(client.put(BASE + f"course-favorites/{course_id}", headers=headers), 409)
    assert (
        _data(client.delete(BASE + f"course-favorites/{course_id}", headers=headers))["favorited"]
        is False
    )
    _data(client.put(BASE + f"course-favorites/{course_id}", headers=headers), 409)
    with Session(application.state.engine) as session:
        assert (
            session.scalar(
                select(CourseFavorite).where(
                    CourseFavorite.user_id == 3, CourseFavorite.course_id == course_id
                )
            )
            is None
        )


@pytest.mark.parametrize(("method", "path"), OPERATIONS)
@pytest.mark.parametrize("body", [b"{}", b"null", b'{"userId":5,"actionId":4,"courseId":4}'])
def test_no_body_contract_rejects_extra_payload_instead_of_accepting_identity_or_target_injection(
    favorite_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    body: bytes,
) -> None:
    client, _ = favorite_app
    _data(
        client.request(
            method,
            BASE + path,
            content=body,
            headers={**_headers(settings), "Content-Type": "application/json"},
        ),
        400,
    )


@pytest.mark.parametrize(("method", "path"), OPERATIONS)
def test_all_routes_reject_unknown_query_and_duplicated_query_keys(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, method: str, path: str
) -> None:
    client, _ = favorite_app
    separator = "&" if "?" in path else "?"
    for query in ("userId=5", "unknown=1", "sort=createdAt"):
        _data(
            client.request(method, BASE + path + separator + query, headers=_headers(settings)), 400
        )
    duplicate = "ids=1&ids=2" if "/status" in path else "page=1&page=2"
    clean_path = path.split("?")[0]
    _data(
        client.request(method, BASE + clean_path + "?" + duplicate, headers=_headers(settings)), 400
    )


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "query",
    ["page=0", "page=-1", "page=1.0", "page=true", "page=１", "size=0", "size=201", "size=1.5"],
)
def test_list_pagination_requires_strict_bounded_decimal_integers(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str, query: str
) -> None:
    client, _ = favorite_app
    _data(client.get(BASE + kind + "-favorites?" + query, headers=_headers(settings)), 400)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("identifier", ["0", "-1", "1.0", "true", "１２", "9223372036854775808"])
def test_write_path_target_ids_are_positive_ascii_sqlite_integer_ids(
    favorite_app: tuple[TestClient, FastAPI],
    settings: Settings,
    kind: str,
    method: str,
    identifier: str,
) -> None:
    client, _ = favorite_app
    _data(
        client.request(
            method, BASE + kind + "-favorites/" + identifier, headers=_headers(settings)
        ),
        400,
    )


@pytest.mark.parametrize("kind", KINDS)
def test_reads_are_real_bounded_sql_without_target_n_plus_one_or_mutations(
    favorite_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, application = favorite_app
    counts: list[int] = []
    for size in (1, 200):
        statements: list[str] = []

        def capture(
            connection: Any,
            cursor: Any,
            statement: str,
            parameters: Any,
            context: Any,
            executemany: bool,
            captured: list[str] = statements,
        ) -> None:
            captured.append(" ".join(statement.upper().split()))

        event.listen(application.state.engine, "before_cursor_execute", capture)
        try:
            data = _data(
                client.get(
                    BASE + kind + "-favorites", params={"size": size}, headers=_headers(settings)
                )
            )
        finally:
            event.remove(application.state.engine, "before_cursor_execute", capture)
        assert data["total"] == 3
        assert any("COUNT(" in statement for statement in statements)
        assert any(" LIMIT " in statement and " OFFSET " in statement for statement in statements)
        assert not any(
            statement.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE"))
            for statement in statements
        )
        counts.append(sum(statement.startswith("SELECT") for statement in statements))
    assert counts[0] == counts[1]
    with sqlite3.connect(f"file:{settings.database_path}?mode=ro", uri=True) as connection:
        before = "\n".join(connection.iterdump())
    for path in READ_PATHS:
        _data(client.get(BASE + path, headers=_headers(settings)))
    with sqlite3.connect(f"file:{settings.database_path}?mode=ro", uri=True) as connection:
        assert "\n".join(connection.iterdump()) == before


def test_favorite_openapi_has_all_eight_operations_exact_safe_shapes_and_no_body_or_422(
    favorite_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = favorite_app
    schema = client.get("/openapi.json").json()
    for kind in KINDS:
        prefix = BASE + kind + "-favorites"
        for path, methods in (
            (prefix, ["get"]),
            (prefix + "/status", ["get"]),
            (prefix + "/{" + kind + "Id}", ["put", "delete"]),
        ):
            for method in methods:
                operation = schema["paths"][path][method]
                assert "requestBody" not in operation
                assert "400" in operation["responses"] and "422" not in operation["responses"]
                query = {
                    row["name"] for row in operation.get("parameters", []) if row["in"] == "query"
                }
                assert query == (
                    {"page", "size"}
                    if path == prefix
                    else {"ids"}
                    if path.endswith("/status")
                    else set()
                )
        assert set(schema["paths"][prefix + "/{" + kind + "Id}"]) == {"put", "delete"}
