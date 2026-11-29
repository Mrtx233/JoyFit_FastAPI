"""店长五项HTTP操作：正式Alembic临时文件库、可信当前门店及严格输入。"""

from __future__ import annotations

import io
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import Permission, Province, RolePermission, Store, User, UserProfile, UserStore
from app.models.base import SHANGHAI

_PERSON_FIELDS = {
    "userId",
    "roleId",
    "username",
    "realName",
    "phone",
    "status",
    "level",
    "avatarUrl",
    "joinTime",
    "expireDate",
}
_STORE_FIELDS = {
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
}
_OPERATIONS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", "/api/manager/store", None),
    ("PATCH", "/api/manager/store", {"city": "新城市"}),
    ("GET", "/api/manager/store/users", None),
    ("GET", "/api/manager/store/user-counts", None),
    ("PUT", "/api/manager/members/3/membership", {"joinTime": None, "expireDate": None}),
]


@pytest.fixture
def manager_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as session, session.begin():
        session.add(Province(province_id=1, province_name="权威测试省"))
        session.flush()
        session.add_all(
            [
                Store(
                    store_id=1,
                    store_name="合成一店",
                    store_type=1,
                    province_id=1,
                    province_name="过期冗余省名",
                    city="原城市",
                    address="原地址",
                    store_lng=Decimal("121.123456"),
                    store_lat=Decimal("31.654321"),
                ),
                Store(store_id=2, store_name="合成二店", store_type=2, province_id=1),
            ]
        )
        for user_id, role_id in (
            (1, 1),
            (2, 2),
            (3, 3),
            (4, 4),
            (5, 3),
            (6, 3),
            (7, 3),
            (8, 2),
            (9, 2),
            (10, 3),
            (11, 4),
        ):
            session.add(
                User(
                    user_id=user_id,
                    role_id=role_id,
                    username=f"ManagerFixture{user_id}",
                    password="合成不可登录密码散列",
                    real_name=f"合成人员{user_id}",
                    phone=f"138000000{user_id:02d}",
                    status=0 if user_id == 10 else 1,
                    auth_version=1,
                )
            )
        session.flush()
        for user_id in (2, 3, 4, 5, 6, 10):
            session.add(
                UserProfile(
                    user_id=user_id,
                    level=7,
                    gender=2,
                    birthday=date(2000, 2, 29),
                    height_cm=Decimal("175.25"),
                    weight_kg=Decimal("65.01"),
                    intro="私人测试简介",
                    create_time=datetime(2026, 1, 1, tzinfo=UTC),
                    join_time=datetime(2026, 1, 1, 8, 15, tzinfo=SHANGHAI),
                    expire_date=date(2027, 1, 1),
                )
            )
        # 特意令时间顺序与id相反、历史角色与当前角色不同，授权只认最新id及当前sys_user。
        session.add_all(
            [
                UserStore(
                    id=1,
                    user_id=2,
                    role_id=2,
                    store_id=2,
                    created_at=datetime(2026, 11, 25, tzinfo=UTC),
                ),
                UserStore(
                    id=2,
                    user_id=2,
                    role_id=2,
                    store_id=1,
                    created_at=datetime(2026, 11, 1, tzinfo=UTC),
                ),
                UserStore(id=3, user_id=3, role_id=3, store_id=1),
                UserStore(id=4, user_id=4, role_id=3, store_id=1),
                UserStore(id=5, user_id=5, role_id=3, store_id=1),
                UserStore(id=6, user_id=5, role_id=3, store_id=2),
                UserStore(id=7, user_id=6, role_id=3, store_id=1),
                UserStore(id=8, user_id=6, role_id=3, store_id=None),
                UserStore(id=9, user_id=7, role_id=3, store_id=1),
                UserStore(id=10, user_id=8, role_id=2, store_id=2),
                UserStore(id=11, user_id=10, role_id=3, store_id=1),
                UserStore(id=12, user_id=11, role_id=4, store_id=2),
                UserStore(id=13, user_id=1, role_id=3, store_id=1),
            ]
        )
    engine.dispose()
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _token(settings: Settings, user_id: int = 2, *, expired: bool = False) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "authVersion": 1,
            "jti": str(uuid4()),
            "iat": int((now - timedelta(hours=1)).timestamp()),
            "exp": int((now + timedelta(minutes=-1 if expired else 10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def _headers(settings: Settings, user_id: int = 2) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


def _data(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"code", "message", "data", "timestamp"}
    assert body["code"] == status
    assert body["timestamp"].endswith("Z")
    for secret in ("合成不可登录密码散列", "authVersion", "usernameKey", "生日"):
        assert secret not in response.text
    if status == 200:
        assert "password" not in response.text
    if status != 200:
        assert "detail" not in body
        if status == 400 and body["data"] is not None:
            assert set(body["data"]) == {"errors"}
            assert body["data"]["errors"]
            assert all(set(error) == {"field", "message"} for error in body["data"]["errors"])
        else:
            assert body["data"] is None
    return body["data"]


def _replace_grants(application: FastAPI, role_id: int, codes: set[str]) -> None:
    with Session(application.state.engine) as session, session.begin():
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        permissions = list(
            session.scalars(select(Permission).where(Permission.permission_code.in_(codes)))
        )
        assert {row.permission_code for row in permissions} == codes
        session.add_all(
            RolePermission(role_id=role_id, permission_id=row.id) for row in permissions
        )


def test_store_uses_latest_id_and_authoritative_province_safe_schema(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = manager_app
    store = _data(client.get("/api/manager/store", headers=_headers(settings)))
    assert set(store) == _STORE_FIELDS
    assert store["storeId"] == 1 and store["storeName"] == "合成一店"
    assert store["provinceName"] == "权威测试省"
    assert store["storeLng"] == 121.123456 and store["storeLat"] == 31.654321
    assert _data(client.get("/api/manager/store", headers=_headers(settings, 8)))["storeId"] == 2


@pytest.mark.parametrize(("method", "path", "payload"), _OPERATIONS)
@pytest.mark.parametrize("credential", ["anonymous", "malformed", "expired"])
def test_manager_endpoints_require_current_authenticated_session(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    credential: str,
) -> None:
    client, _ = manager_app
    headers = (
        {}
        if credential == "anonymous"
        else {
            "Authorization": "Bearer invalid"
            if credential == "malformed"
            else f"Bearer {_token(settings, expired=True)}"
        }
    )
    _data(client.request(method, path, headers=headers, json=payload), 401)


@pytest.mark.parametrize(("method", "path", "payload"), _OPERATIONS)
@pytest.mark.parametrize(("user_id", "role_id"), [(1, 1), (3, 3), (4, 4)])
def test_misgranted_manager_permissions_do_not_bypass_role_partition(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    user_id: int,
    role_id: int,
) -> None:
    client, application = manager_app
    _replace_grants(
        application,
        role_id,
        {"manager:select", "manager:store:update", "manager:membership:update"},
    )
    _data(client.request(method, path, headers=_headers(settings, user_id), json=payload), 403)


@pytest.mark.parametrize(("method", "path", "payload"), _OPERATIONS)
@pytest.mark.parametrize("binding", ["none", "latest-null"])
def test_manager_without_current_store_has_no_historical_fallback(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    binding: str,
) -> None:
    client, application = manager_app
    user_id = 9 if binding == "none" else 2
    if binding == "latest-null":
        with Session(application.state.engine) as session, session.begin():
            session.add(UserStore(user_id=2, role_id=2, store_id=None))
    _data(client.request(method, path, headers=_headers(settings, user_id), json=payload), 403)


@pytest.mark.parametrize(
    ("method", "path", "payload", "code"),
    [
        ("GET", "/api/manager/store", None, "manager:select"),
        ("GET", "/api/manager/store/users", None, "manager:select"),
        ("GET", "/api/manager/store/user-counts", None, "manager:select"),
        ("PATCH", "/api/manager/store", {"city": "单独写权限"}, "manager:store:update"),
        (
            "PUT",
            "/api/manager/members/3/membership",
            {"joinTime": None, "expireDate": None},
            "manager:membership:update",
        ),
    ],
)
def test_precise_read_write_permissions_are_independent(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    code: str,
) -> None:
    client, application = manager_app
    _replace_grants(application, 2, {code})
    _data(client.request(method, path, headers=_headers(settings), json=payload))
    _replace_grants(application, 2, {"profile:all", "manager:self:update"})
    _data(client.request(method, path, headers=_headers(settings), json=payload), 403)


@pytest.mark.parametrize(
    ("query", "ids", "counts"),
    [
        ({}, [3, 4, 7], {"total": 3, "members": 2, "coaches": 1}),
        ({"status": "all"}, [3, 4, 7, 10], {"total": 4, "members": 3, "coaches": 1}),
        ({"status": "0"}, [10], {"total": 1, "members": 1, "coaches": 0}),
        ({"status": "1"}, [3, 4, 7], {"total": 3, "members": 2, "coaches": 1}),
    ],
)
def test_people_and_counts_have_matching_current_store_status_filter(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    query: dict[str, str],
    ids: list[int],
    counts: dict[str, int],
) -> None:
    client, _ = manager_app
    page = _data(client.get("/api/manager/store/users", headers=_headers(settings), params=query))
    assert [row["userId"] for row in page["records"]] == ids
    assert page["total"] == len(ids) and page["page"] == 1 and page["size"] == 10
    assert (
        _data(
            client.get("/api/manager/store/user-counts", headers=_headers(settings), params=query)
        )
        == counts
    )
    for row in page["records"]:
        assert set(row) == _PERSON_FIELDS
        assert row["roleId"] in (3, 4)
        assert not {"birthday", "heightCm", "weightKg", "intro", "profileId"} & row.keys()
    missing_profile = next((row for row in page["records"] if row["userId"] == 7), None)
    if missing_profile is not None:
        assert all(
            missing_profile[key] is None for key in ("level", "avatarUrl", "joinTime", "expireDate")
        )


def test_people_paginate_in_database_stably_and_filter_current_role(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = manager_app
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
        page = _data(
            client.get(
                "/api/manager/store/users",
                headers=_headers(settings),
                params={"page": 2, "size": 1},
            )
        )
    finally:
        event.remove(application.state.engine, "before_cursor_execute", observe)
    assert [row["userId"] for row in page["records"]] == [4]
    assert page["total"] == 3 and page["totalPages"] == 3
    assert any("LIMIT" in statement.upper() and "OFFSET" in statement.upper() for statement in sql)
    assert any("COUNT(" in statement.upper() for statement in sql)
    assert not any(
        statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for statement in sql
    )
    for role, expected in ((3, [3, 7, 10]), (4, [4])):
        page = _data(
            client.get(
                "/api/manager/store/users",
                headers=_headers(settings),
                params={"roleId": role, "status": "all"},
            )
        )
        assert [row["userId"] for row in page["records"]] == expected
    empty = _data(
        client.get(
            "/api/manager/store/users",
            headers=_headers(settings),
            params={"page": 10**50, "size": 1},
        )
    )
    assert empty["records"] == [] and empty["total"] == 3
    with Session(application.state.engine) as session, session.begin():
        user = session.get(User, 3)
        assert user is not None
        user.role_id = 2
    page = _data(client.get("/api/manager/store/users", headers=_headers(settings)))
    assert [row["userId"] for row in page["records"]] == [4, 7]


def test_store_patch_preserves_omitted_clears_nullable_fields_and_changes_only_own_store(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = manager_app
    changed = _data(
        client.patch(
            "/api/manager/store",
            headers=_headers(settings),
            json={
                "storeName": "  新合成店名  ",
                "storeType": 2,
                "city": None,
                "district": "  新区  ",
                "storePhone": "  前台123  ",
                "storeIntroduction": "  纯文本介绍😀  ",
                "businessHours": "  每天8点  ",
                "isOperating": 0,
                "storeLng": -180,
                "storeLat": 90,
            },
        )
    )
    assert changed["storeId"] == 1 and changed["provinceName"] == "权威测试省"
    assert changed["storeName"] == "新合成店名" and changed["storeType"] == 2
    assert (
        changed["city"] is None and changed["address"] == "原地址" and changed["district"] == "新区"
    )
    assert changed["storePhone"] == "前台123" and changed["storeIntroduction"] == "纯文本介绍😀"
    assert changed["isOperating"] == 0 and (changed["storeLng"], changed["storeLat"]) == (-180, 90)
    cleared = _data(
        client.patch(
            "/api/manager/store",
            headers=_headers(settings),
            json={
                "storeLng": None,
                "storeLat": None,
                "address": "   ",
                "storeIntroduction": "",
                "storeImageUrl": None,
            },
        )
    )
    assert all(
        cleared[key] is None
        for key in ("storeLng", "storeLat", "address", "storeIntroduction", "storeImageUrl")
    )
    assert (
        _data(client.get("/api/manager/store", headers=_headers(settings, 8)))["storeName"]
        == "合成二店"
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"provinceId": 1},
        {"provinceName": "伪造省"},
        {"storeId": 2},
        {"userId": 8},
        {"storeName": None},
        {"storeName": "  "},
        {"storeName": "名" * 65},
        {"storeType": None},
        {"storeType": True},
        {"storeType": "1"},
        {"storeType": 3},
        {"isOperating": None},
        {"isOperating": True},
        {"isOperating": "1"},
        {"isOperating": 2},
        {"city": "x" * 65},
        {"address": "x" * 256},
        {"storePhone": "x" * 21},
        {"businessHours": "x" * 65},
        {"storeIntroduction": "x" * 20001},
        {"storeIntroduction": "😀" * 16384},
        {"city": "a\x00b"},
        {"city": "\ud800"},
        {"storeLng": 1},
        {"storeLat": 1},
        {"storeLng": None},
        {"storeLng": 0, "storeLat": None},
        {"storeLng": 180.000001, "storeLat": 0},
        {"storeLng": 0, "storeLat": -90.000001},
        {"storeLng": 1.0000001, "storeLat": 0},
        {"storeLng": "1", "storeLat": "2"},
        {"storeLng": True, "storeLat": 1},
        {"storeImageUrl": "javascript:alert(1)"},
        {"storeImageUrl": "//example.invalid/image.png"},
        {"storeImageUrl": "https:///missing-host"},
        {"storeImageUrl": "/uploads/avatar/../private.png"},
    ],
)
def test_store_patch_rejects_invalid_white_list_scalar_text_and_coordinate_pair_atomically(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, _ = manager_app
    before = _data(client.get("/api/manager/store", headers=_headers(settings)))
    # ensure_ascii保留不成对surrogate用于服务端UTF-8校验，不让HTTPX编码提前失败。
    import json

    response = client.patch(
        "/api/manager/store",
        headers={**_headers(settings), "Content-Type": "application/json"},
        content=json.dumps(payload, ensure_ascii=True),
    )
    _data(response, 400)
    assert _data(client.get("/api/manager/store", headers=_headers(settings))) == before


def test_store_text_and_coordinate_exact_boundaries_and_explicit_external_image_are_accepted(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = manager_app
    changed = _data(
        client.patch(
            "/api/manager/store",
            headers=_headers(settings),
            json={
                "storeName": "店" * 64,
                "address": "址" * 255,
                "storePhone": "电" * 20,
                "storeIntroduction": "😀" * 16383,
                "storeLng": 180,
                "storeLat": -90,
                "storeImageUrl": "https://cdn.example.invalid/store.png",
            },
        )
    )
    assert (
        changed["storeName"] == "店" * 64
        and changed["storeImageUrl"] == "https://cdn.example.invalid/store.png"
    )
    assert (changed["storeLng"], changed["storeLat"]) == (180, -90)


def _upload(client: TestClient, settings: Settings, user_id: int) -> str:
    source = io.BytesIO()
    with Image.new("RGB", (2, 3), color="red") as image:
        image.save(source, format="PNG")
    response = client.post(
        "/api/uploads/images",
        headers=_headers(settings, user_id),
        files={"file": ("synthetic.png", source.getvalue(), "image/png")},
    )
    return str(_data(response)["url"])


def test_store_local_image_requires_current_manager_upload_and_real_file_then_null_can_clear(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, _ = manager_app
    own = _upload(client, settings, 2)
    other = _upload(client, settings, 3)
    _data(
        client.patch(
            "/api/manager/store", headers=_headers(settings), json={"storeImageUrl": other}
        ),
        403,
    )
    _data(
        client.patch(
            "/api/manager/store",
            headers=_headers(settings),
            json={"storeImageUrl": "/uploads/avatar/unowned.png"},
        ),
        403,
    )
    assert (
        _data(
            client.patch(
                "/api/manager/store", headers=_headers(settings), json={"storeImageUrl": own}
            )
        )["storeImageUrl"]
        == own
    )
    assert client.get(own).status_code == 200
    assert (
        _data(
            client.patch(
                "/api/manager/store", headers=_headers(settings), json={"storeImageUrl": None}
            )
        )["storeImageUrl"]
        is None
    )
    (settings.avatar_dir / own.rsplit("/", 1)[1]).unlink()
    _data(
        client.patch("/api/manager/store", headers=_headers(settings), json={"storeImageUrl": own}),
        404,
    )


def test_existing_legacy_store_image_can_be_kept_but_is_still_safely_read(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
) -> None:
    client, application = manager_app
    value = "/uploads/avatar/legacy-store.png"
    with Image.new("RGB", (2, 2), color="white") as image:
        image.save(settings.avatar_dir / "legacy-store.png", format="PNG")
    with Session(application.state.engine) as session, session.begin():
        store = session.get(Store, 1)
        assert store is not None
        store.store_image_url = value
    assert (
        _data(
            client.patch(
                "/api/manager/store", headers=_headers(settings), json={"storeImageUrl": value}
            )
        )["storeImageUrl"]
        == value
    )
    (settings.avatar_dir / "legacy-store.png").unlink()
    _data(
        client.patch(
            "/api/manager/store", headers=_headers(settings), json={"storeImageUrl": value}
        ),
        404,
    )


@pytest.mark.parametrize("user_id", [3, 7, 10])
def test_membership_updates_current_member_profile_without_touching_other_fields(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
) -> None:
    client, application = manager_app
    with Session(application.state.engine) as session:
        user = session.get(User, user_id)
        assert user is not None
        before = (
            user.username,
            user.phone,
            user.password,
            user.auth_version,
            user.role_id,
            user.status,
        )
    value = {"joinTime": "2026-12-01T08:15:16.123456+08:00", "expireDate": "2026-12-01"}
    result = _data(
        client.put(
            f"/api/manager/members/{user_id}/membership", headers=_headers(settings), json=value
        )
    )
    assert result == {"userId": user_id, **value}
    with Session(application.state.engine) as session:
        user = session.get(User, user_id)
        assert user is not None
        assert (
            user.username,
            user.phone,
            user.password,
            user.auth_version,
            user.role_id,
            user.status,
        ) == before
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
        assert profile is not None
        if user_id == 7:
            assert profile.create_time is not None and profile.create_time.utcoffset() == timedelta(
                0
            )
            assert profile.level is None and profile.gender is None
        else:
            assert profile.level == 7 and profile.intro == "私人测试简介"


@pytest.mark.parametrize(
    "value",
    [
        {"joinTime": None, "expireDate": None},
        {"joinTime": None, "expireDate": "2025-01-01"},
        {"joinTime": "2026-12-01T23:59:59+08:00", "expireDate": None},
    ],
)
def test_membership_explicit_null_is_preserved_and_no_renewal_payment_is_invented(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    value: dict[str, Any],
) -> None:
    client, _ = manager_app
    assert _data(
        client.put("/api/manager/members/3/membership", headers=_headers(settings), json=value)
    ) == {"userId": 3, **value}


@pytest.mark.parametrize(
    ("target", "status"),
    [(1, 403), (2, 403), (4, 403), (5, 403), (6, 403), (8, 403), (11, 403), (9999, 404)],
)
def test_membership_rejects_nonmember_cross_store_unbound_and_unknown_target(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    target: int,
    status: int,
) -> None:
    client, _ = manager_app
    _data(
        client.put(
            f"/api/manager/members/{target}/membership",
            headers=_headers(settings),
            json={"joinTime": None, "expireDate": None},
        ),
        status,
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"joinTime": None},
        {"expireDate": None},
        {"joinTime": None, "expireDate": None, "level": 8},
        {"joinTime": None, "expireDate": None, "userId": 7},
        {"joinTime": None, "expireDate": None, "phone": "13800000012"},
        {"joinTime": None, "expireDate": None, "password": "should-not-set"},
        {"joinTime": "2026-12-02T08:00:00+08:00", "expireDate": "2026-12-01"},
        {"joinTime": "2026-12-01T00:00:00Z", "expireDate": None},
        {"joinTime": "2026-12-01T08:00:00", "expireDate": None},
        {"joinTime": "2026-12-01", "expireDate": None},
        {"joinTime": 1796083200, "expireDate": None},
        {"joinTime": True, "expireDate": None},
        {"joinTime": None, "expireDate": "2026-02-30"},
        {"joinTime": None, "expireDate": "2026-12-01T00:00:00+08:00"},
        {"joinTime": None, "expireDate": 1796083200},
    ],
)
def test_membership_strict_two_keys_and_shanghai_date_rules_reject_without_partial_write(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    payload: dict[str, Any],
) -> None:
    client, application = manager_app
    with Session(application.state.engine) as session:
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == 3))
        assert profile is not None
        before = (profile.join_time, profile.expire_date, profile.level)
    _data(
        client.put("/api/manager/members/3/membership", headers=_headers(settings), json=payload),
        400,
    )
    with Session(application.state.engine) as session:
        profile = session.scalar(select(UserProfile).where(UserProfile.user_id == 3))
        assert profile is not None
        assert (profile.join_time, profile.expire_date, profile.level) == before


@pytest.mark.parametrize(("method", "path", "payload"), _OPERATIONS)
def test_manager_routes_reject_extra_or_duplicate_query(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
) -> None:
    client, _ = manager_app
    for query in ([("storeId", "2")], [("unknown", "x")], [("status", "1"), ("status", "all")]):
        _data(
            client.request(method, path, headers=_headers(settings), params=query, json=payload),
            400,
        )


@pytest.mark.parametrize(
    "path", ["/api/manager/store", "/api/manager/store/users", "/api/manager/store/user-counts"]
)
@pytest.mark.parametrize("body", [b"{}", b"null", b'{"storeId":2}'])
def test_bodyless_manager_reads_reject_nonempty_body(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    path: str,
    body: bytes,
) -> None:
    client, _ = manager_app
    _data(client.request("GET", path, headers=_headers(settings), content=body), 400)


@pytest.mark.parametrize(
    "query",
    [
        {"page": "0"},
        {"page": "1.0"},
        {"page": "true"},
        {"page": "１２"},
        {"size": "0"},
        {"size": "201"},
        {"size": "1.0"},
        {"roleId": "1"},
        {"roleId": "2"},
        {"roleId": "3.0"},
        {"roleId": "true"},
        {"status": "2"},
        {"status": "true"},
        {"status": "ALL"},
    ],
)
def test_personnel_strict_filters_and_pagination(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    query: dict[str, str],
) -> None:
    client, _ = manager_app
    _data(client.get("/api/manager/store/users", headers=_headers(settings), params=query), 400)


@pytest.mark.parametrize("query", [{"roleId": "3"}, {"page": "1"}, {"status": "2"}, {"status": ""}])
def test_count_filter_does_not_accept_role_or_pagination(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    query: dict[str, str],
) -> None:
    client, _ = manager_app
    _data(
        client.get("/api/manager/store/user-counts", headers=_headers(settings), params=query), 400
    )


@pytest.mark.parametrize("identifier", ["0", "-1", "1.0", "true", "１２", "9223372036854775808"])
def test_membership_path_requires_positive_sqlite_integer(
    manager_app: tuple[TestClient, FastAPI],
    settings: Settings,
    identifier: str,
) -> None:
    client, _ = manager_app
    _data(
        client.put(
            f"/api/manager/members/{identifier}/membership",
            headers=_headers(settings),
            json={"joinTime": None, "expireDate": None},
        ),
        400,
    )


def test_manager_openapi_exact_operations_safe_outputs_and_real_400_contract(
    manager_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = manager_app
    schema = client.get("/openapi.json").json()
    operations = {
        path: set(item)
        for path, item in schema["paths"].items()
        if path.startswith("/api/manager/")
    }
    assert operations == {
        "/api/manager/store": {"get", "patch"},
        "/api/manager/store/users": {"get"},
        "/api/manager/store/user-counts": {"get"},
        "/api/manager/members/{userId}/membership": {"put"},
        "/api/manager/store-course-schedules": {"get", "post"},
        "/api/manager/store-course-schedules/{scheduleId}": {"get", "patch", "delete"},
    }
    for path, methods in operations.items():
        for method in methods:
            responses = schema["paths"][path][method]["responses"]
            assert {"200", "400", "401", "403"} <= responses.keys()
            assert "422" not in responses
    membership = schema["paths"]["/api/manager/members/{userId}/membership"]["put"]
    reference = membership["requestBody"]["content"]["application/json"]["schema"]["$ref"].rsplit(
        "/", 1
    )[1]
    body = schema["components"]["schemas"][reference]
    assert set(body["required"]) == {"joinTime", "expireDate"}
    assert body["additionalProperties"] is False
