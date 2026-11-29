"""管理员九操作HTTP验收：安全档案、原子批改、持久失效及当前门店。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import bcrypt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Course, CourseCategory, StoreCourseSchedule, User, UserProfile, UserStore
from app.models.base import SHANGHAI
from app.schemas.admin_users import AdminProfileFields
from tests.test_manager import (
    _data as _manager_data,
)
from tests.test_manager import (
    _replace_grants,
    _token,
    _upload,
)
from tests.test_manager import (
    manager_app as manager_app,
)

_BASE = "/api/admin/users"
_OPERATIONS: list[tuple[str, str, dict[str, Any] | None, str]] = [
    ("GET", _BASE, None, "admin:select"),
    ("GET", f"{_BASE}/role-counts", None, "admin:select"),
    ("GET", f"{_BASE}/3", None, "admin:select"),
    ("GET", "/api/admin/statistics", None, "admin:select"),
    (
        "POST",
        _BASE,
        {"user": {"username": "显式新账号", "password": "  合成密码  ", "roleId": 3}},
        "admin:users:create",
    ),
    ("PATCH", f"{_BASE}/3", {"user": {"realName": "改名"}}, "admin:users:update"),
    (
        "PATCH",
        f"{_BASE}/batch",
        {"items": [{"userId": 3, "profile": {"intro": "批改"}}]},
        "admin:users:update",
    ),
    ("DELETE", f"{_BASE}/3", None, "admin:users:deactivate"),
    ("PUT", f"{_BASE}/3/store", {"storeId": 2}, "admin:users:assign-store"),
]


def _data(response: Any, status: int = 200) -> Any:
    if status != 400:
        return _manager_data(response, status)
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"code", "message", "data", "timestamp"}
    assert body["code"] == status and body["timestamp"].endswith("Z")
    assert "合成不可登录密码散列" not in response.text
    if body["data"] is not None:
        assert set(body["data"]) == {"errors"}
        assert body["data"]["errors"]
        assert all(set(error) == {"field", "message"} for error in body["data"]["errors"])
    return body["data"]


def _headers(settings: Settings, user_id: int = 1) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


@pytest.fixture
def admin_app(manager_app: tuple[TestClient, FastAPI]) -> Iterator[tuple[TestClient, FastAPI]]:
    client, application = manager_app
    with Session(application.state.engine) as session, session.begin():
        session.add(CourseCategory(category_id=1, category_name="管理员合成分类", status=1))
        session.flush()
        session.add(
            Course(
                course_id=1,
                course_name="管理员合成课程",
                category_id=1,
                duration_minutes=120,
                status=1,
            )
        )
    yield client, application


def _user(client: TestClient, settings: Settings, user_id: int = 3) -> dict[str, Any]:
    data: dict[str, Any] = _data(client.get(f"{_BASE}/{user_id}", headers=_headers(settings)))
    return data


def _future_schedule(application: FastAPI, *, status: int = 1, past: bool = False) -> None:
    start = datetime(2020 if past else 2035, 1, 1, 8, tzinfo=SHANGHAI)
    with Session(application.state.engine) as session, session.begin():
        session.add(
            StoreCourseSchedule(
                store_id=1,
                course_id=1,
                coach_id=4,
                course_date=start.date(),
                start_time=start,
                end_time=start + timedelta(minutes=120),
                duration_minutes=120,
                classroom_name="合成教室",
                status=status,
            )
        )


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
@pytest.mark.parametrize("credential", ["anonymous", "malformed", "expired"])
def test_admin_endpoints_require_current_authentication(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
    credential: str,
) -> None:
    client, _ = admin_app
    headers = (
        {}
        if credential == "anonymous"
        else {
            "Authorization": "Bearer invalid"
            if credential == "malformed"
            else f"Bearer {_token(settings, 1, expired=True)}"
        }
    )
    _data(client.request(method, path, headers=headers, json=payload), 401)


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
@pytest.mark.parametrize(("user_id", "role_id"), [(2, 2), (3, 3), (4, 4)])
def test_misgranted_admin_permissions_cannot_escape_role_partition(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
    user_id: int,
    role_id: int,
) -> None:
    client, application = admin_app
    _replace_grants(application, role_id, {code})
    _data(client.request(method, path, headers=_headers(settings, user_id), json=payload), 403)


@pytest.mark.parametrize(("method", "path", "payload", "code"), _OPERATIONS)
def test_exact_permissions_are_required_without_implicit_admin_superuser_or_select(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
) -> None:
    client, application = admin_app
    _replace_grants(application, 1, {code})
    _data(client.request(method, path, headers=_headers(settings), json=payload))
    _replace_grants(application, 1, {"profile:all"})
    _data(client.request(method, path, headers=_headers(settings), json=payload), 403)


def test_safe_nested_schema_current_store_and_missing_profile(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = admin_app
    member = _user(client, settings)
    assert set(member) == {"user", "profile", "currentStore"}
    assert set(member["user"]) == {"userId", "roleId", "username", "realName", "phone", "status"}
    assert member["profile"]["birthday"] == "2000-02-29"
    assert member["profile"]["heightCm"] == 175.25 and member["profile"]["level"] == 7
    assert member["profile"]["joinTime"].endswith("+08:00") and member["profile"][
        "createTime"
    ].endswith("Z")
    assert member["currentStore"]["provinceName"] == "权威测试省"
    assert _user(client, settings, 5)["currentStore"]["storeId"] == 2
    assert _user(client, settings, 6)["currentStore"] is None
    assert _user(client, settings, 7)["profile"] is None
    _data(client.get(f"{_BASE}/999", headers=_headers(settings)), 404)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, list(range(1, 12))),
        ({"status": "0"}, [10]),
        ({"status": "1", "roleId": 3}, [3, 5, 6, 7]),
        ({"storeId": 1}, [1, 2, 3, 4, 7, 10]),
        ({"storeId": 2}, [5, 8, 11]),
        ({"storeId": 999}, []),
    ],
)
def test_sql_pagination_and_role_counts_use_matching_current_store_status_filters(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    filters: dict[str, Any],
    expected: list[int],
) -> None:
    client, _ = admin_app
    page = _data(client.get(_BASE, headers=_headers(settings), params={**filters, "size": 200}))
    assert [row["user"]["userId"] for row in page["records"]] == expected
    assert page["total"] == len(expected)
    if "roleId" not in filters:
        counts = _data(
            client.get(f"{_BASE}/role-counts", headers=_headers(settings), params=filters)
        )
        actual = {
            role: sum(row["user"]["roleId"] == role for row in page["records"])
            for role in range(1, 5)
        }
        assert counts == {
            "total": len(expected),
            "records": [{"roleId": role, "count": actual[role]} for role in range(1, 5)],
        }


def test_list_uses_database_limit_and_stable_ids_huge_page_and_all_state_statistics(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    sql: list[str] = []

    def observe(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        sql.append(statement)

    event.listen(application.state.engine, "before_cursor_execute", observe)
    try:
        page = _data(client.get(_BASE, headers=_headers(settings), params={"size": 2, "page": 2}))
    finally:
        event.remove(application.state.engine, "before_cursor_execute", observe)
    assert [row["user"]["userId"] for row in page["records"]] == [3, 4]
    assert page["total"] == 11 and page["totalPages"] == 6
    assert any("LIMIT" in statement and "OFFSET" in statement for statement in sql)
    assert not any(statement.startswith(("UPDATE", "INSERT", "DELETE")) for statement in sql)
    empty = _data(client.get(_BASE, headers=_headers(settings), params={"page": 10**50}))
    assert empty["records"] == [] and empty["total"] == 11
    stats = _data(client.get("/api/admin/statistics", headers=_headers(settings)))
    assert stats["userTotal"] == 11 and stats["roleCounts"] == [
        {"roleId": 1, "count": 1},
        {"roleId": 2, "count": 3},
        {"roleId": 3, "count": 5},
        {"roleId": 4, "count": 2},
    ]
    assert stats["resourceCounts"] == {
        "slogans": 0,
        "activities": 0,
        "storeProvinces": 1,
        "stores": 2,
        "actionCategories": 0,
        "actions": 0,
        "courseCategories": 1,
        "courses": 1,
    }


@pytest.mark.parametrize("with_profile", [False, True])
def test_explicit_create_cost12_preserves_password_spaces_and_creates_one_to_one_profile(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    with_profile: bool,
) -> None:
    client, application = admin_app
    password = "  合成密码  "
    payload: dict[str, Any] = {
        "user": {"username": "  StraßE新账号  ", "password": password, "roleId": 3}
    }
    if with_profile:
        payload["profile"] = {
            "level": 99,
            "gender": 2,
            "birthday": "2001-01-01",
            "heightCm": 180.25,
            "weightKg": 75.12,
            "intro": "  新介绍  ",
            "joinTime": "2026-01-01T08:13:14+08:00",
            "expireDate": "2026-12-31",
        }
    created = _data(client.post(_BASE, headers=_headers(settings), json=payload))
    uid = created["user"]["userId"]
    assert created["user"]["username"] == "StraßE新账号" and created["user"]["status"] == 1
    assert created["currentStore"] is None and created["profile"]["createTime"].endswith("Z")
    assert created["profile"]["level"] == (99 if with_profile else None)
    with Session(application.state.engine) as session:
        user = session.get(User, uid)
        assert user is not None and user.username_key == "strasse新账号"
        assert user.password.startswith("$2b$12$") and bcrypt.checkpw(
            password.encode(), user.password.encode()
        )
        assert not bcrypt.checkpw(password.strip().encode(), user.password.encode())
        assert (
            session.scalar(
                select(func.count()).select_from(UserProfile).where(UserProfile.user_id == uid)
            )
            == 1
        )
    _data(
        client.post(
            _BASE,
            headers=_headers(settings),
            json={"user": {"username": "STRASSE新账号", "password": password, "roleId": 3}},
        ),
        409,
    )


@pytest.mark.parametrize(
    "user_change", [{"username": "新显示用户名"}, {"roleId": 4}, {"status": 0}]
)
def test_sensitive_user_changes_invalidate_old_tokens_persistently_once(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_change: dict[str, Any],
) -> None:
    client, application = admin_app
    old = _headers(settings, 3)
    changed = _data(
        client.patch(f"{_BASE}/3", headers=_headers(settings), json={"user": user_change})
    )
    assert all(changed["user"][name] == value for name, value in user_change.items())
    _data(client.get("/api/me", headers=old), 401)
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 2
    _data(client.patch(f"{_BASE}/3", headers=_headers(settings), json={"user": user_change}))
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 2
    if user_change.get("status") == 0:
        _data(client.patch(f"{_BASE}/3", headers=_headers(settings), json={"user": {"status": 1}}))
        _data(client.get("/api/me", headers=old), 401)


def test_profile_patch_preserves_omitted_clears_nullable_and_validates_merged_membership(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = admin_app
    before = _user(client, settings)
    _data(
        client.patch(
            f"{_BASE}/3",
            headers=_headers(settings),
            json={"profile": {"joinTime": "2028-01-01T08:00:00+08:00"}},
        ),
        400,
    )
    assert _user(client, settings) == before
    changed = _data(
        client.patch(
            f"{_BASE}/3",
            headers=_headers(settings),
            json={
                "user": {"realName": "  新名  ", "phone": None},
                "profile": {"intro": " ", "heightCm": None, "level": None, "joinTime": None},
            },
        )
    )
    assert changed["user"]["realName"] == "新名" and changed["user"]["phone"] is None
    assert all(
        changed["profile"][key] is None for key in ("intro", "heightCm", "level", "joinTime")
    )
    assert (
        changed["profile"]["expireDate"] == "2027-01-01"
        and changed["profile"]["birthday"] == before["profile"]["birthday"]
    )
    new_profile = _data(
        client.patch(f"{_BASE}/7", headers=_headers(settings), json={"profile": {"gender": 1}})
    )["profile"]
    assert new_profile["gender"] == 1 and new_profile["createTime"].endswith("Z")


@pytest.mark.parametrize("batch", [False, True])
def test_status_one_to_zero_requires_extra_deactivate_permission_but_restore_does_not(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    batch: bool,
) -> None:
    client, application = admin_app
    _replace_grants(application, 1, {"admin:users:update"})
    path = f"{_BASE}/batch" if batch else f"{_BASE}/3"
    payload = (
        {"items": [{"userId": 3, "user": {"status": 0}}]} if batch else {"user": {"status": 0}}
    )
    _data(client.patch(path, headers=_headers(settings), json=payload), 403)
    _data(client.patch(f"{_BASE}/10", headers=_headers(settings), json={"user": {"status": 1}}))
    _replace_grants(application, 1, {"admin:users:update", "admin:users:deactivate"})
    _data(client.patch(path, headers=_headers(settings), json=payload))


@pytest.mark.parametrize("operation", ["delete", "patch", "batch"])
def test_current_administrator_cannot_be_deactivated_even_if_another_admin_exists(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    operation: str,
) -> None:
    client, application = admin_app
    with Session(application.state.engine) as session, session.begin():
        session.add(
            User(
                user_id=12,
                role_id=1,
                username="另一个管理员",
                password="合成不可登录",
                status=1,
                auth_version=1,
            )
        )
    if operation == "delete":
        response = client.delete(f"{_BASE}/1", headers=_headers(settings))
    else:
        payload: dict[str, Any] = {"user": {"status": 0}}
        if operation == "batch":
            payload = {"items": [{"userId": 1, **payload}]}
        response = client.patch(
            f"{_BASE}/batch" if operation == "batch" else f"{_BASE}/1",
            headers=_headers(settings),
            json=payload,
        )
    _data(response, 409)
    assert _user(client, settings, 1)["user"]["status"] == 1


def test_last_admin_final_batch_state_and_cross_admin_unbinding_preserve_history(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    _data(client.patch(f"{_BASE}/1", headers=_headers(settings), json={"user": {"roleId": 3}}), 409)
    # 同批先降旧管理员、后升新管理员；必须根据整批最终状态判定。
    result = _data(
        client.patch(
            f"{_BASE}/batch",
            headers=_headers(settings),
            json={
                "items": [
                    {"userId": 1, "user": {"roleId": 3}},
                    {"userId": 3, "user": {"roleId": 1}},
                ]
            },
        )
    )
    assert result["updatedCount"] == 2 and [row["user"]["userId"] for row in result["records"]] == [
        1,
        3,
    ]
    assert all(row["currentStore"] is None for row in result["records"])
    with Session(application.state.engine) as session:
        for uid in (1, 3):
            relations = list(
                session.scalars(
                    select(UserStore).where(UserStore.user_id == uid).order_by(UserStore.id)
                )
            )
            assert (
                len(relations) == 2
                and relations[-1].store_id is None
                and relations[0].store_id == 1
            )
            user = session.get(User, uid)
            assert user is not None and user.auth_version == 2


@pytest.mark.parametrize("fault", ["missing", "unique", "membership", "self_disable"])
def test_batch_one_failure_rolls_back_prior_valid_account_and_profile_changes(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    fault: str,
) -> None:
    client, _ = admin_app
    before = _user(client, settings)
    second = {
        "missing": {"userId": 999, "profile": {"intro": "不存在"}},
        "unique": {"userId": 5, "user": {"username": "ManagerFixture2"}},
        "membership": {"userId": 5, "profile": {"joinTime": "2028-01-01T08:00:00+08:00"}},
        "self_disable": {"userId": 1, "user": {"status": 0}},
    }[fault]
    _data(
        client.patch(
            f"{_BASE}/batch",
            headers=_headers(settings),
            json={
                "items": [
                    {
                        "userId": 3,
                        "user": {"username": "未提交用户名"},
                        "profile": {"intro": "未提交简介"},
                    },
                    second,
                ]
            },
        ),
        404 if fault == "missing" else 400 if fault == "membership" else 409,
    )
    assert _user(client, settings) == before


def test_batch_unique_name_and_phone_exchange_is_atomic_and_results_follow_input_order(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    three, five = _user(client, settings), _user(client, settings, 5)
    result = _data(
        client.patch(
            f"{_BASE}/batch",
            headers=_headers(settings),
            json={
                "items": [
                    {
                        "userId": 5,
                        "user": {
                            "username": three["user"]["username"],
                            "phone": three["user"]["phone"],
                        },
                    },
                    {
                        "userId": 3,
                        "user": {
                            "username": five["user"]["username"],
                            "phone": five["user"]["phone"],
                        },
                    },
                ]
            },
        )
    )
    assert [row["user"]["userId"] for row in result["records"]] == [5, 3]
    assert result["records"][0]["user"]["phone"] == three["user"]["phone"]
    with Session(application.state.engine) as session:
        assert all(
            user.auth_version == 2
            for user in session.scalars(select(User).where(User.user_id.in_([3, 5])))
        )


def test_delete_is_persistent_disable_preserving_history_and_repeated_delete_is_noop(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    before = _user(client, settings)
    old = _headers(settings, 3)
    _data(client.delete(f"{_BASE}/3", headers=_headers(settings)))
    _data(client.delete(f"{_BASE}/3", headers=_headers(settings)))
    disabled = _user(client, settings)
    assert (
        disabled["profile"] == before["profile"]
        and disabled["currentStore"] == before["currentStore"]
    )
    assert disabled["user"]["status"] == 0
    _data(client.get("/api/me", headers=old), 401)
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 2
    _data(client.delete(f"{_BASE}/999", headers=_headers(settings)), 404)


def test_store_assignment_idempotency_transfer_history_and_explicit_unbound_marker(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    first = _data(client.put(f"{_BASE}/3/store", headers=_headers(settings), json={"storeId": 1}))
    assert first == _data(
        client.put(f"{_BASE}/3/store", headers=_headers(settings), json={"storeId": 1})
    )
    moved = _data(client.put(f"{_BASE}/3/store", headers=_headers(settings), json={"storeId": 2}))
    assert moved["relationId"] > first["relationId"]
    assert _user(client, settings)["currentStore"]["storeId"] == 2
    with Session(application.state.engine) as session:
        assert (
            session.scalar(
                select(func.count()).select_from(UserStore).where(UserStore.user_id == 3)
            )
            == 2
        )
    _data(client.put(f"{_BASE}/1/store", headers=_headers(settings), json={"storeId": 1}), 400)
    _data(client.put(f"{_BASE}/999/store", headers=_headers(settings), json={"storeId": 1}), 404)
    _data(client.put(f"{_BASE}/3/store", headers=_headers(settings), json={"storeId": 999}), 404)
    _data(client.patch(f"{_BASE}/3", headers=_headers(settings), json={"user": {"roleId": 1}}))
    _data(client.patch(f"{_BASE}/3", headers=_headers(settings), json={"user": {"roleId": 2}}))
    assert _user(client, settings)["currentStore"] is None
    assigned = _data(
        client.put(f"{_BASE}/3/store", headers=_headers(settings), json={"storeId": 1})
    )
    assert assigned["relationId"] > moved["relationId"]


@pytest.mark.parametrize("operation", ["delete", "disable", "demote", "transfer"])
def test_future_active_coach_schedule_protects_disable_demotion_and_transfer(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    operation: str,
) -> None:
    client, application = admin_app
    _future_schedule(application)
    if operation == "delete":
        response = client.delete(f"{_BASE}/4", headers=_headers(settings))
    elif operation == "transfer":
        response = client.put(f"{_BASE}/4/store", headers=_headers(settings), json={"storeId": 2})
    else:
        response = client.patch(
            f"{_BASE}/4",
            headers=_headers(settings),
            json={"user": {"status": 0} if operation == "disable" else {"roleId": 3}},
        )
    _data(response, 409)
    assert (
        _user(client, settings, 4)["user"]["status"] == 1
        and _user(client, settings, 4)["user"]["roleId"] == 4
    )
    # 同店幂等绑定不影响排课，不误报409。
    _data(client.put(f"{_BASE}/4/store", headers=_headers(settings), json={"storeId": 1}))


@pytest.mark.parametrize(("past", "status"), [(True, 1), (False, 0)])
def test_past_or_cancelled_coach_schedule_does_not_block_transfer(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    past: bool,
    status: int,
) -> None:
    client, application = admin_app
    _future_schedule(application, status=status, past=past)
    _data(client.put(f"{_BASE}/4/store", headers=_headers(settings), json={"storeId": 2}))


def test_admin_avatar_uses_target_upload_ownership_and_real_file_existence(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    own_admin, own_target = _upload(client, settings, 1), _upload(client, settings, 3)
    _data(
        client.patch(
            f"{_BASE}/3", headers=_headers(settings), json={"profile": {"avatarUrl": own_admin}}
        ),
        403,
    )
    changed = _data(
        client.patch(
            f"{_BASE}/3", headers=_headers(settings), json={"profile": {"avatarUrl": own_target}}
        )
    )
    assert changed["profile"]["avatarUrl"] == own_target
    (application.state.settings.avatar_dir / own_target.rsplit("/", 1)[-1]).unlink()
    _data(
        client.patch(
            f"{_BASE}/3", headers=_headers(settings), json={"profile": {"avatarUrl": own_target}}
        ),
        404,
    )
    _data(
        client.patch(
            f"{_BASE}/3", headers=_headers(settings), json={"profile": {"avatarUrl": None}}
        )
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"user": None},
        {"profile": None},
        {"user": {}},
        {"profile": {}},
        {"user": {"username": None}},
        {"user": {"username": " "}},
        {"user": {"username": "x" * 65}},
        {"user": {"roleId": None}},
        {"user": {"roleId": True}},
        {"user": {"roleId": "1"}},
        {"user": {"roleId": 5}},
        {"user": {"status": None}},
        {"user": {"status": True}},
        {"user": {"phone": "138bad"}},
        {"user": {"password": "禁止重置他人密码"}},
        {"user": {"authVersion": 3}},
        {"user": {"usernameKey": "privileged"}},
        {"profile": {"level": -1}},
        {"profile": {"level": True}},
        {"profile": {"level": 100}},
        {"profile": {"gender": 3}},
        {"profile": {"birthday": "2999-01-01"}},
        {"profile": {"birthday": "2000-1-1"}},
        {"profile": {"birthday": "2000-01-01T00:00:00Z"}},
        {"profile": {"heightCm": "170"}},
        {"profile": {"heightCm": 1.001}},
        {"profile": {"heightCm": True}},
        {"profile": {"weightKg": 0}},
        {"profile": {"weightKg": 1000}},
        {"profile": {"intro": "x" * 20001}},
        {"profile": {"intro": "😀" * 16384}},
        {"profile": {"intro": "a\x00b"}},
        {"profile": {"intro": "\ud800"}},
        {"profile": {"avatarUrl": "https://example.invalid/x.png"}},
        {"profile": {"avatarUrl": "/uploads/avatar/../x.png"}},
        {"profile": {"profileId": 5}},
        {"profile": {"userId": 5}},
        {"profile": {"createTime": "2020-01-01T00:00:00Z"}},
        {"profile": {"joinTime": "2026-01-01T08:00:00Z"}},
        {"profile": {"expireDate": "bad"}},
        {"storeId": 2},
        {"user": {"real_name": "非法"}},
    ],
)
def test_patch_nested_whitelists_and_scalar_boundaries_are_strict_and_atomic(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = admin_app
    before = _user(client, settings)
    _data(
        client.patch(
            f"{_BASE}/3",
            headers={**_headers(settings), "Content-Type": "application/json"},
            content=json.dumps(payload, ensure_ascii=True),
        ),
        400,
    )
    assert _user(client, settings) == before


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"user": None},
        {"user": {}},
        {"user": {"username": "new", "roleId": 3}},
        {"user": {"username": "new", "password": "short", "roleId": 3}},
        {"user": {"username": "new", "password": "😀" * 19, "roleId": 3}},
        {"user": {"username": "new", "password": "validlong", "roleId": True}},
        {"user": {"username": "new", "password": "validlong", "roleId": 3, "userId": 99}},
        {"user": {"username": "new", "password": "validlong", "roleId": 3}, "profile": None},
    ],
)
def test_create_requires_explicit_valid_credentials_and_rejects_ids(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = admin_app
    _data(client.post(_BASE, headers=_headers(settings), json=payload), 400)
    assert _data(client.get(_BASE, headers=_headers(settings)))["total"] == 11


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"items": []},
        {"items": [{"userId": 3}]},
        {
            "items": [
                {"userId": 3, "user": {"realName": "a"}},
                {"userId": 3, "user": {"realName": "b"}},
            ]
        },
        {"items": [{"userId": 3, "user": {"password": "禁止重置"}}]},
        {"items": [{"userId": "3", "profile": {"intro": "非法类型"}}]},
        {"items": [{"userId": i, "profile": {"intro": "超500"}} for i in range(1, 502)]},
    ],
)
def test_batch_bounds_unique_ids_and_nonempty_items(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = admin_app
    _data(client.patch(f"{_BASE}/batch", headers=_headers(settings), json=payload), 400)


@pytest.mark.parametrize(
    "query",
    [
        {"size": 201},
        {"page": 0},
        {"size": "1.0"},
        {"roleId": 0},
        {"roleId": "true"},
        {"roleId": 5},
        {"storeId": 0},
        {"status": "true"},
        {"username": "unsupported"},
        {"role_id": 3},
    ],
)
def test_admin_list_strict_queries(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    query: dict[str, Any],
) -> None:
    client, _ = admin_app
    _data(client.get(_BASE, headers=_headers(settings), params=query), 400)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"storeId": None},
        {"storeId": True},
        {"storeId": "1"},
        {"storeId": 0},
        {"storeId": 2**63},
        {"storeId": 1, "userId": 5},
    ],
)
def test_assign_store_strict_body(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = admin_app
    _data(client.put(f"{_BASE}/3/store", headers=_headers(settings), json=payload), 400)


def test_read_delete_body_rejection_duplicate_queries_and_static_routes(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = admin_app
    for path in (_BASE, f"{_BASE}/role-counts", f"{_BASE}/3", "/api/admin/statistics"):
        _data(client.request("GET", path, headers=_headers(settings), json={"unexpected": 1}), 400)
    _data(
        client.request("DELETE", f"{_BASE}/3", headers=_headers(settings), json={"unexpected": 1}),
        400,
    )
    _data(
        client.get(_BASE, headers=_headers(settings), params=[("status", "1"), ("status", "0")]),
        400,
    )
    _data(client.get(f"{_BASE}/role-counts", headers=_headers(settings), params={"roleId": 3}), 400)
    _data(
        client.patch(
            f"{_BASE}/batch",
            headers=_headers(settings),
            json={"items": [{"userId": 7, "profile": {"intro": "静态路由优先"}}]},
        )
    )


def test_batch_accepts_500_distinct_users_and_preserves_exact_input_order(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = admin_app
    with Session(application.state.engine) as session, session.begin():
        session.add_all(
            User(
                user_id=uid,
                role_id=3,
                username=f"Batch500_{uid}",
                password="合成不可登录",
                status=1,
                auth_version=1,
            )
            for uid in range(100, 600)
        )
    ids = list(reversed(range(100, 600)))
    result = _data(
        client.patch(
            f"{_BASE}/batch",
            headers=_headers(settings),
            json={"items": [{"userId": uid, "user": {"realName": "合法500边界"}} for uid in ids]},
        )
    )
    assert result["updatedCount"] == 500
    assert [row["user"]["userId"] for row in result["records"]] == ids
    assert all(row["user"]["realName"] == "合法500边界" for row in result["records"])


@pytest.mark.parametrize("user_change", [{"username": "managerfixture2"}, {"phone": "13800000002"}])
def test_patch_unique_name_or_phone_conflict_rolls_back_profile_too(
    admin_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_change: dict[str, Any],
) -> None:
    client, _ = admin_app
    before = _user(client, settings)
    _data(
        client.patch(
            f"{_BASE}/3",
            headers=_headers(settings),
            json={
                "user": user_change,
                "profile": {"intro": "冲突时不可持久化"},
            },
        ),
        409,
    )
    assert _user(client, settings) == before


def test_actual_openapi_patch_objects_allow_omission_but_never_explicit_null(
    admin_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = admin_app
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ("AdminUserPatch", "AdminUserBatchItem"):
        for field in ("user", "profile"):
            definition = schemas[name]["properties"][field]
            assert {"type": "null"} not in definition.get("anyOf", [])
            assert definition.get("type") != "null" and "default" not in definition
            assert "$ref" in definition


def test_actual_openapi_nested_patch_fields_have_no_business_defaults(
    admin_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = admin_app
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ("UserPatch", "AdminProfilePatch"):
        patch = schemas[name]
        assert not patch.get("required", [])
        assert patch["additionalProperties"] is False
        assert all("default" not in field for field in patch["properties"].values())
    # 创建默认不受更新注解影响，更新的可空和不可空字段类型仍保持原规则。
    assert schemas["UserCreate"]["properties"]["status"]["default"] == 1
    assert AdminProfileFields.model_json_schema()["properties"]["intro"]["default"] is None
    assert schemas["UserPatch"]["properties"]["roleId"]["type"] == "integer"
    assert {"type": "null"} in schemas["AdminProfilePatch"]["properties"]["intro"]["anyOf"]
