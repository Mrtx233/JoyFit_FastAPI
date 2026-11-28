from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from typing import Any

import bcrypt
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import Permission, Province, RolePermission, Store, User, UserProfile, UserStore
from app.models.base import SHANGHAI

# 所有账号、凭据、手机号和档案均为临时文件库中的合成测试数据。
_PASSWORD = "  step08 original  "
_PROFILE_FIELDS = {
    "profileId",
    "userId",
    "level",
    "gender",
    "birthday",
    "heightCm",
    "weightKg",
    "avatarUrl",
    "intro",
    "createTime",
    "joinTime",
    "expireDate",
}


@pytest.fixture(autouse=True)
def fast_real_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    original = bcrypt.gensalt

    def test_salt(rounds: int = 12, prefix: bytes = b"2b") -> bytes:
        assert rounds == 12
        return original(rounds=4, prefix=prefix)

    monkeypatch.setattr(bcrypt, "gensalt", test_salt)


@pytest.fixture
def me_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    password_hash = bcrypt.hashpw(_PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode()
    with Session(engine) as session:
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
                    store_lng=Decimal("121.123456"),
                    store_lat=Decimal("31.654321"),
                ),
                Store(store_id=2, store_name="合成二店", store_type=2, province_id=1),
            ]
        )
        for user_id, role_id in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 3), (6, 3)):
            session.add(
                User(
                    user_id=user_id,
                    role_id=role_id,
                    username=f"Step08User{user_id}",
                    password=password_hash,
                    real_name=f"合成人员{user_id}",
                    phone=f"1380000000{user_id}",
                    status=1,
                    auth_version=1,
                )
            )
        session.flush()
        for user_id in (1, 2, 3, 4, 6):
            session.add(
                UserProfile(
                    profile_id=user_id,
                    user_id=user_id,
                    level=7,
                    gender=2,
                    birthday=date(2000, 2, 29),
                    height_cm=Decimal("175.25"),
                    weight_kg=Decimal("65.01"),
                    avatar_url="/avatar/legacy-step08.png",
                    intro="原始简介",
                    create_time=datetime(2026, 1, 1, 0, tzinfo=UTC),
                    join_time=datetime(2026, 1, 1, 8, 15, tzinfo=SHANGHAI),
                    expire_date=date(2027, 1, 1),
                )
            )
        session.add_all(
            [
                UserStore(
                    id=1,
                    user_id=3,
                    role_id=3,
                    store_id=1,
                    created_at=datetime(2026, 11, 20, tzinfo=UTC),
                ),
                UserStore(
                    id=2,
                    user_id=3,
                    role_id=4,
                    store_id=2,
                    created_at=datetime(2026, 11, 1, tzinfo=UTC),
                ),
                UserStore(id=3, user_id=2, role_id=2, store_id=1),
                UserStore(id=4, user_id=2, role_id=2, store_id=None),
                UserStore(id=5, user_id=4, role_id=3, store_id=1),
                UserStore(id=6, user_id=6, role_id=3, store_id=1),
                UserStore(id=7, user_id=1, role_id=1, store_id=1),
            ]
        )
        session.commit()
    engine.dispose()
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _token(settings: Settings, user_id: int, *, auth_version: int = 1) -> str:
    now = datetime.now(UTC).replace(microsecond=0)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid.uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": auth_version,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def _headers(settings: Settings, user_id: int = 3) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


def _replace_grants(application: FastAPI, role_id: int, codes: set[str]) -> None:
    with Session(application.state.engine) as session:
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        permissions = session.scalars(
            select(Permission).where(Permission.permission_code.in_(codes))
        ).all()
        assert {permission.permission_code for permission in permissions} == codes
        session.add_all(
            RolePermission(role_id=role_id, permission_id=permission.id)
            for permission in permissions
        )
        session.commit()


def _password_body(new_password: str = "  replacement pass  ") -> dict[str, str]:
    return {
        "oldPassword": _PASSWORD,
        "newPassword": new_password,
        "confirmNewPassword": new_password,
    }


def _assert_safe_response(text: str) -> None:
    for private_value in (_PASSWORD, "$2a$", "$2b$", "authVersion", "usernameKey"):
        assert private_value not in text


@pytest.mark.parametrize("user_id", [1, 2, 3, 4])
def test_profile_reads_only_current_users_camel_case_safe_profile(
    me_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int
) -> None:
    client, _ = me_app
    response = client.get("/api/me/profile", headers=_headers(settings, user_id))
    assert response.status_code == response.json()["code"] == 200
    profile = response.json()["data"]
    assert set(profile) == _PROFILE_FIELDS
    assert profile["userId"] == user_id
    assert profile["profileId"] == user_id
    assert profile["heightCm"] == 175.25 and profile["weightKg"] == 65.01
    assert isinstance(profile["heightCm"], int | float)
    assert profile["birthday"] == "2000-02-29"
    assert profile["createTime"].endswith("Z")
    assert profile["joinTime"] == "2026-01-01T08:15:00+08:00"
    assert profile["expireDate"] == "2027-01-01"
    _assert_safe_response(response.text)


def test_missing_profile_returns_null_and_account_only_patch_does_not_create_one(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    headers = _headers(settings, 5)
    assert client.get("/api/me/profile", headers=headers).json()["data"] is None
    response = client.patch("/api/me/profile", headers=headers, json={"realName": "新姓名"})
    assert response.status_code == 200
    assert response.json()["data"]["profile"] is None
    with Session(application.state.engine) as session:
        assert session.scalar(select(UserProfile).where(UserProfile.user_id == 5)) is None


def test_first_profile_write_creates_only_ordinary_fields_and_utc_audit_time(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    response = client.patch(
        "/api/me/profile", headers=_headers(settings, 5), json={"intro": "  新简介  "}
    )
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert set(data) == {"user", "profile", "reauthRequired"}
    assert data["reauthRequired"] is False
    profile = data["profile"]
    assert profile["userId"] == 5 and profile["intro"] == "新简介"
    assert profile["createTime"].endswith("Z")
    assert profile["level"] is None
    assert profile["joinTime"] is None and profile["expireDate"] is None
    with Session(application.state.engine) as session:
        saved = session.scalar(select(UserProfile).where(UserProfile.user_id == 5))
        assert saved is not None and saved.intro == "新简介"
        assert saved.create_time is not None and saved.create_time.tzinfo is UTC


@pytest.mark.parametrize(
    ("user_id", "expected_store"), [(1, 1), (2, None), (3, 2), (4, 1), (5, None)]
)
def test_current_store_uses_highest_relation_id_and_respects_explicit_unbinding(
    me_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    expected_store: int | None,
) -> None:
    client, _ = me_app
    response = client.get("/api/me/store", headers=_headers(settings, user_id))
    assert response.status_code == response.json()["code"] == 200
    store = response.json()["data"]
    if expected_store is None:
        assert store is None
    else:
        assert store["storeId"] == expected_store
        assert store["provinceName"] == "权威测试省"
        if expected_store == 1:
            assert store["storeLng"] == 121.123456 and store["storeLat"] == 31.654321
    _assert_safe_response(response.text)


def test_store_history_is_self_scoped_paginated_and_stably_sorted_by_id(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = me_app
    headers = _headers(settings)
    for page, expected_id in ((1, 2), (2, 1), (3, None), (10**30, None)):
        response = client.get(
            "/api/me/store-relations", headers=headers, params={"page": page, "size": 1}
        )
        assert response.status_code == response.json()["code"] == 200
        data = response.json()["data"]
        assert set(data) == {"records", "total", "totalPages", "page", "size"}
        assert data["total"] == data["totalPages"] == 2
        assert data["page"] == page and data["size"] == 1
        if expected_id is None:
            assert data["records"] == []
        else:
            record = data["records"][0]
            assert set(record) == {"id", "userId", "roleId", "storeId", "createdAt"}
            assert record["id"] == expected_id and record["userId"] == 3
            assert record["createdAt"].endswith("Z")
    unbound = client.get("/api/me/store-relations", headers=_headers(settings, 2))
    assert unbound.json()["data"]["records"][0]["storeId"] is None
    empty = client.get("/api/me/store-relations", headers=_headers(settings, 5))
    assert empty.json()["data"] == {
        "records": [],
        "total": 0,
        "totalPages": 0,
        "page": 1,
        "size": 10,
    }


@pytest.mark.parametrize(
    "query", [{"page": 0}, {"size": 0}, {"size": 201}, {"page": "1.5"}, {"userId": 6}]
)
def test_store_history_rejects_invalid_paging_and_caller_selected_identity(
    me_app: tuple[TestClient, FastAPI], settings: Settings, query: dict[str, Any]
) -> None:
    client, _ = me_app
    response = client.get("/api/me/store-relations", headers=_headers(settings), params=query)
    assert response.status_code == response.json()["code"] == 400


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/me/profile", None),
        ("GET", "/api/me/store", None),
        ("GET", "/api/me/store-relations", None),
        ("PATCH", "/api/me/profile", {"phone": None}),
        ("PUT", "/api/me/password", _password_body()),
    ],
)
def test_me_endpoints_require_authentication(
    me_app: tuple[TestClient, FastAPI], method: str, path: str, body: dict[str, Any] | None
) -> None:
    client, _ = me_app
    response = client.request(method, path, json=body)
    assert response.status_code == response.json()["code"] == 401


@pytest.mark.parametrize(
    ("user_id", "role_id", "read_grant", "profile_status"),
    [
        (1, 1, "admin:select", 200),
        (2, 2, "manager:select", 403),
        (3, 3, "member:select", 403),
        (4, 4, "member:select", 403),
    ],
)
def test_read_permissions_keep_profile_current_store_and_history_distinct(
    me_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    read_grant: str,
    profile_status: int,
) -> None:
    client, application = me_app
    _replace_grants(application, role_id, {read_grant})
    headers = _headers(settings, user_id)
    assert client.get("/api/me/profile", headers=headers).status_code == profile_status
    assert client.get("/api/me/store", headers=headers).status_code == (
        403 if role_id == 1 else 200
    )
    assert client.get("/api/me/store-relations", headers=headers).status_code == 403
    assert client.get("/api/me", headers=headers).status_code == 200


@pytest.mark.parametrize("user_id", [1, 2, 3, 4])
def test_profile_write_needs_no_read_permission_and_keeps_other_accounts_unchanged(
    me_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int
) -> None:
    client, application = me_app
    _replace_grants(application, user_id, {"profile:update"})
    headers = _headers(settings, user_id)
    response = client.patch(
        "/api/me/profile", headers=headers, json={"realName": "  修改本人  ", "intro": "新简介"}
    )
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert data["user"]["userId"] == user_id and data["user"]["realName"] == "修改本人"
    assert data["profile"]["intro"] == "新简介" and data["reauthRequired"] is False
    assert client.get("/api/me/profile", headers=headers).status_code == 403
    assert client.get("/api/me", headers=headers).status_code == 200
    with Session(application.state.engine) as session:
        other = session.get(User, 6)
        own = session.get(User, user_id)
        assert other is not None and other.real_name == "合成人员6"
        assert own is not None and own.auth_version == 1
    _assert_safe_response(response.text)


@pytest.mark.parametrize(
    ("user_id", "role_id", "grant"),
    [(2, 2, "manager:self:update"), (3, 3, "member:self:update"), (4, 4, "member:self:update")],
)
def test_self_write_permission_allows_phone_only_but_rejects_mixed_field_updates(
    me_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    grant: str,
) -> None:
    client, application = me_app
    _replace_grants(application, role_id, {grant})
    headers = _headers(settings, user_id)
    response = client.patch("/api/me/profile", headers=headers, json={"phone": None})
    assert response.status_code == 200 and response.json()["data"]["user"]["phone"] is None
    for body in (
        {"phone": "13900000009", "realName": "越权"},
        {"intro": None},
        {"username": f"Step08User{user_id}"},
    ):
        response = client.patch("/api/me/profile", headers=headers, json=body)
        assert response.status_code == response.json()["code"] == 403
    with Session(application.state.engine) as session:
        user = session.get(User, user_id)
        assert user is not None and user.phone is None and user.real_name == f"合成人员{user_id}"
    assert client.get("/api/me", headers=headers).status_code == 200


@pytest.mark.parametrize(
    ("role_id", "grant"),
    [
        (1, "member:self:update"),
        (2, "member:self:update"),
        (3, "manager:self:update"),
        (4, "manager:self:update"),
    ],
)
def test_misassigned_role_specific_grants_never_allow_phone_or_password_changes(
    me_app: tuple[TestClient, FastAPI], settings: Settings, role_id: int, grant: str
) -> None:
    client, application = me_app
    _replace_grants(application, role_id, {grant})
    headers = _headers(settings, role_id)
    assert client.patch("/api/me/profile", headers=headers, json={"phone": None}).status_code == 403
    assert client.put("/api/me/password", headers=headers, json=_password_body()).status_code == 403


def test_read_permission_never_grants_any_profile_or_password_write(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    _replace_grants(application, 3, {"profile:all"})
    headers = _headers(settings)
    assert client.get("/api/me/profile", headers=headers).status_code == 200
    assert client.patch("/api/me/profile", headers=headers, json={"phone": None}).status_code == 403
    assert (
        client.patch("/api/me/profile", headers=headers, json={"intro": "写入"}).status_code == 403
    )
    assert client.put("/api/me/password", headers=headers, json=_password_body()).status_code == 403


def test_patch_preserves_omitted_fields_and_membership_fields(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = me_app
    headers = _headers(settings)
    before = client.get("/api/me/profile", headers=headers).json()["data"]
    response = client.patch("/api/me/profile", headers=headers, json={"intro": "  替换简介  "})
    assert response.status_code == 200
    after = response.json()["data"]["profile"]
    assert after == {**before, "intro": "替换简介"}
    assert response.json()["data"]["user"]["phone"] == "13800000003"


@pytest.mark.parametrize(
    "field",
    ["realName", "phone", "gender", "birthday", "heightCm", "weightKg", "avatarUrl", "intro"],
)
def test_explicit_null_clears_nullable_fields_without_clearing_omitted_values(
    me_app: tuple[TestClient, FastAPI], settings: Settings, field: str
) -> None:
    client, application = me_app
    response = client.patch("/api/me/profile", headers=_headers(settings), json={field: None})
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    target = data["user"] if field in {"phone", "realName"} else data["profile"]
    assert target[field] is None
    assert data["reauthRequired"] is False
    assert data["profile"]["level"] == 7 and data["profile"]["expireDate"] == "2027-01-01"
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 1


@pytest.mark.parametrize("field", ["realName", "phone", "avatarUrl", "intro"])
def test_nullable_text_whitespace_normalizes_to_null(
    me_app: tuple[TestClient, FastAPI], settings: Settings, field: str
) -> None:
    client, _ = me_app
    response = client.patch("/api/me/profile", headers=_headers(settings), json={field: " \t\n "})
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert (data["user"] if field in {"realName", "phone"} else data["profile"])[field] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("roleId", 1),
        ("status", 0),
        ("level", 99),
        ("joinTime", "2026-01-01T08:00:00+08:00"),
        ("expireDate", "2030-01-01"),
        ("userId", 6),
        ("profileId", 6),
        ("authVersion", 99),
        ("usernameKey", "other"),
        ("password", "unexpected credential"),
        ("createTime", "2026-01-01T00:00:00Z"),
        ("unknown", "value"),
        ("real_name", "snake case"),
        ("height_cm", 180),
    ],
)
def test_patch_rejects_protected_unknown_and_internal_alias_fields_without_partial_write(
    me_app: tuple[TestClient, FastAPI], settings: Settings, field: str, value: Any
) -> None:
    client, application = me_app
    response = client.patch(
        "/api/me/profile", headers=_headers(settings), json={"realName": "应回滚", field: value}
    )
    assert response.status_code == response.json()["code"] == 400
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        profile = session.get(UserProfile, 3)
        assert user is not None and user.real_name == "合成人员3" and user.role_id == 3
        assert (
            profile is not None and profile.level == 7 and profile.expire_date == date(2027, 1, 1)
        )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": None},
        {"username": " \t "},
        {"username": "x" * 65},
        {"username": 123},
        {"realName": "名" * 65},
        {"realName": 123},
        {"phone": "12800000001"},
        {"phone": "1380000000a"},
        {"phone": True},
        {"gender": 3},
        {"gender": True},
        {"gender": "1"},
        {"birthday": "2026-02-30"},
        {"birthday": "2000-02-29T00:00:00Z"},
        {"birthday": ""},
        {"heightCm": 0},
        {"heightCm": 300.01},
        {"heightCm": 175.251},
        {"heightCm": True},
        {"heightCm": "175.25"},
        {"weightKg": 0},
        {"weightKg": 1000},
        {"weightKg": 65.011},
        {"weightKg": "65.01"},
        {"intro": "x" * 20001},
        {"intro": "😀" * 17000},
        {"intro": "含\x00空字符"},
    ],
)
def test_patch_rejects_invalid_or_coerced_scalar_values(
    me_app: tuple[TestClient, FastAPI], settings: Settings, body: dict[str, Any]
) -> None:
    client, _ = me_app
    response = client.patch("/api/me/profile", headers=_headers(settings), json=body)
    assert response.status_code == response.json()["code"] == 400
    _assert_safe_response(response.text)


def test_profile_accepts_boundary_numbers_and_rejects_birthday_after_shanghai_today(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = me_app
    today = datetime.now(SHANGHAI).date()
    response = client.patch(
        "/api/me/profile",
        headers=_headers(settings),
        json={"birthday": today.isoformat(), "heightCm": 300, "weightKg": 999.99, "gender": 0},
    )
    assert response.status_code == 200
    profile = response.json()["data"]["profile"]
    assert profile["heightCm"] == 300 and profile["weightKg"] == 999.99 and profile["gender"] == 0
    future = client.patch(
        "/api/me/profile",
        headers=_headers(settings),
        json={"birthday": (today + timedelta(days=1)).isoformat()},
    )
    assert future.status_code == future.json()["code"] == 400


@pytest.mark.parametrize(
    "avatar",
    [
        "https://example.invalid/avatar.png",
        "file:///private/test.png",
        "/uploads/avatar/../other.png",
        "../other.png",
        "/avatar/new-image.png",
    ],
)
def test_avatar_rejects_external_urls_traversal_and_new_legacy_alias_bindings(
    me_app: tuple[TestClient, FastAPI], settings: Settings, avatar: str
) -> None:
    client, _ = me_app
    response = client.patch(
        "/api/me/profile", headers=_headers(settings), json={"avatarUrl": avatar}
    )
    assert response.status_code == response.json()["code"] == 400


def test_avatar_cannot_bind_another_accounts_existing_canonical_file(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    filename = "00000000-0000-4000-8000-000000000006.png"
    url = f"/uploads/avatar/{filename}"
    settings.avatar_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1, 1), color="white").save(settings.avatar_dir / filename)
    with Session(application.state.engine) as session:
        other = session.get(UserProfile, 6)
        assert other is not None
        other.avatar_url = url
        session.commit()
    response = client.patch("/api/me/profile", headers=_headers(settings), json={"avatarUrl": url})
    assert response.status_code == response.json()["code"] == 403


def test_existing_own_canonical_avatar_can_be_retained_only_while_file_exists(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    filename = "00000000-0000-4000-8000-000000000003.png"
    url = f"/uploads/avatar/{filename}"
    image_path = settings.avatar_dir / filename
    Image.new("RGB", (1, 1), color="white").save(image_path)
    with Session(application.state.engine) as session:
        profile = session.get(UserProfile, 3)
        assert profile is not None
        profile.avatar_url = url
        session.commit()
    headers = _headers(settings)
    retained = client.patch("/api/me/profile", headers=headers, json={"avatarUrl": url})
    assert retained.status_code == retained.json()["code"] == 200
    assert retained.json()["data"]["profile"]["avatarUrl"] == url
    image_path.unlink()
    missing = client.patch("/api/me/profile", headers=headers, json={"avatarUrl": url})
    assert missing.status_code == missing.json()["code"] == 404


@pytest.mark.parametrize(
    "body",
    [
        {"username": " STEP08USER6 ", "intro": "不得落库"},
        {"phone": "13800000006", "realName": "不得落库"},
    ],
)
def test_username_casefold_and_phone_conflicts_rollback_all_fields(
    me_app: tuple[TestClient, FastAPI], settings: Settings, body: dict[str, str]
) -> None:
    client, application = me_app
    headers = _headers(settings)
    response = client.patch("/api/me/profile", headers=headers, json=body)
    assert response.status_code == response.json()["code"] == 409
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        profile = session.get(UserProfile, 3)
        assert user is not None and user.username == "Step08User3" and user.auth_version == 1
        assert user.phone == "13800000003" and user.real_name == "合成人员3"
        assert profile is not None and profile.intro == "原始简介"
    assert client.get("/api/me", headers=headers).status_code == 200


def test_unicode_casefold_collision_is_checked_for_username_change(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    with Session(application.state.engine) as session:
        other = session.get(User, 6)
        assert other is not None
        other.username = "Straße"
        session.commit()
    response = client.patch(
        "/api/me/profile", headers=_headers(settings), json={"username": "STRASSE"}
    )
    assert response.status_code == response.json()["code"] == 409


def test_same_trimmed_username_is_idempotent_and_keeps_current_session(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    headers = _headers(settings)
    response = client.patch(
        "/api/me/profile", headers=headers, json={"username": "  Step08User3  "}
    )
    assert response.status_code == 200
    assert response.json()["data"]["reauthRequired"] is False
    assert client.get("/api/me", headers=headers).status_code == 200
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 1


@pytest.mark.parametrize("username", ["  Step08Renamed  ", "step08user3"])
def test_username_change_invalidates_all_old_sessions_across_restart(
    me_app: tuple[TestClient, FastAPI], settings: Settings, username: str
) -> None:
    client, application = me_app
    tokens = [_token(settings, 3), _token(settings, 3)]
    headers = {"Authorization": f"Bearer {tokens[0]}"}
    response = client.patch("/api/me/profile", headers=headers, json={"username": username})
    assert response.status_code == response.json()["code"] == 200
    assert response.json()["data"]["reauthRequired"] is True
    assert response.json()["data"]["user"]["username"] == username.strip()
    assert "token" not in response.json()["data"]
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 2
        assert (
            user.username == username.strip() and user.username_key == username.strip().casefold()
        )
    with TestClient(create_app(settings)) as restarted:
        for token in tokens:
            stale = {"Authorization": f"Bearer {token}"}
            assert restarted.get("/api/me/profile", headers=stale).status_code == 401
            assert restarted.post("/api/auth/refresh", headers=stale).status_code == 401
            assert restarted.post("/api/auth/logout", headers=stale).status_code == 401
        login = restarted.post(
            "/api/auth/login", json={"username": username.strip(), "password": _PASSWORD}
        )
        assert login.status_code == 200
        fresh = {"Authorization": f"Bearer {login.json()['data']['token']}"}
        assert restarted.get("/api/me", headers=fresh).status_code == 200
    _assert_safe_response(response.text)


@pytest.mark.parametrize(
    ("user_id", "role_id", "grant"),
    [
        (1, 1, "profile:update"),
        (2, 2, "manager:self:update"),
        (3, 3, "member:self:update"),
        (4, 4, "member:self:update"),
    ],
)
def test_password_change_uses_self_write_permission_and_revokes_every_old_session(
    me_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    grant: str,
) -> None:
    client, application = me_app
    _replace_grants(application, role_id, {grant})
    tokens = [_token(settings, user_id), _token(settings, user_id)]
    new_password = "  replacement pass  "
    response = client.put(
        "/api/me/password",
        headers={"Authorization": f"Bearer {tokens[0]}"},
        json=_password_body(new_password),
    )
    assert response.status_code == response.json()["code"] == 200
    assert response.json()["data"] == {"reauthRequired": True}
    _assert_safe_response(response.text)
    assert new_password not in response.text
    with Session(application.state.engine) as session:
        user = session.get(User, user_id)
        other = session.get(User, 6)
        assert user is not None and user.auth_version == 2
        assert bcrypt.checkpw(new_password.encode(), user.password.encode())
        assert not bcrypt.checkpw(new_password.strip().encode(), user.password.encode())
        assert other is not None and other.auth_version == 1
        assert bcrypt.checkpw(_PASSWORD.encode(), other.password.encode())
    with TestClient(create_app(settings)) as restarted:
        for token in tokens:
            stale = {"Authorization": f"Bearer {token}"}
            assert restarted.get("/api/me", headers=stale).status_code == 401
            assert restarted.post("/api/auth/refresh", headers=stale).status_code == 401
            assert restarted.post("/api/auth/logout", headers=stale).status_code == 401
        for password, status in (
            (_PASSWORD, 401),
            (new_password.strip(), 401),
            (new_password, 200),
        ):
            login = restarted.post(
                "/api/auth/login", json={"username": f"Step08User{user_id}", "password": password}
            )
            assert login.status_code == status


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"oldPassword": _PASSWORD, "newPassword": "123456"},
        {**_password_body(), "confirmNewPassword": "different"},
        {**_password_body(), "oldPassword": _PASSWORD.strip()},
        {**_password_body(), "oldPassword": None},
        {**_password_body(), "newPassword": None},
        {**_password_body(), "userId": 6},
        {"old_password": _PASSWORD, "new_password": "123456", "confirm_new_password": "123456"},
        _password_body("12345"),
        _password_body("汉" * 25),
        _password_body("x" * 73),
    ],
)
def test_password_rejects_wrong_old_password_invalid_confirmation_and_invalid_values_atomically(
    me_app: tuple[TestClient, FastAPI], settings: Settings, body: dict[str, Any]
) -> None:
    client, application = me_app
    headers = _headers(settings)
    response = client.put("/api/me/password", headers=headers, json=body)
    assert response.status_code == response.json()["code"] == 400
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 1
        assert bcrypt.checkpw(_PASSWORD.encode(), user.password.encode())
    assert client.get("/api/me", headers=headers).status_code == 200
    _assert_safe_response(response.text)


@pytest.mark.parametrize("new_password", ["汉" * 24, " " * 6, "x" * 72])
def test_password_accepts_exact_72_utf8_bytes_and_untrimmed_six_spaces(
    me_app: tuple[TestClient, FastAPI], settings: Settings, new_password: str
) -> None:
    client, application = me_app
    response = client.put(
        "/api/me/password", headers=_headers(settings), json=_password_body(new_password)
    )
    assert response.status_code == response.json()["code"] == 200
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and bcrypt.checkpw(new_password.encode(), user.password.encode())


def test_concurrent_password_changes_atomically_accept_the_old_session_only_once(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    headers = _headers(settings)
    barrier = Barrier(2)
    new_password = "single winning credential"

    def change_once() -> int:
        barrier.wait(timeout=5)
        response = client.put(
            "/api/me/password", headers=headers, json=_password_body(new_password)
        )
        assert response.status_code == response.json()["code"]
        return int(response.status_code)

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: change_once(), range(2)))
    assert sorted(outcomes) == [200, 401]
    with Session(application.state.engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 2
        assert bcrypt.checkpw(new_password.encode(), user.password.encode())


def test_profile_storage_failure_rolls_back_account_profile_and_auth_version(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    engine: Engine = application.state.engine
    headers = _headers(settings, 5)

    def fail_profile_insert(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if "INSERT INTO sys_user_profile" in statement:
            raise sqlite3.OperationalError("injected profile storage failure")

    event.listen(engine, "before_cursor_execute", fail_profile_insert)
    try:
        response = client.patch(
            "/api/me/profile",
            headers=headers,
            json={"username": "MustNotPersist", "phone": "13900000005", "intro": "不得部分保存"},
        )
    finally:
        event.remove(engine, "before_cursor_execute", fail_profile_insert)
    assert response.status_code == response.json()["code"] == 500
    assert "injected" not in response.text
    with Session(engine) as session:
        user = session.get(User, 5)
        assert user is not None and user.username == "Step08User5" and user.auth_version == 1
        assert user.phone == "13800000005"
        assert session.scalar(select(UserProfile).where(UserProfile.user_id == 5)) is None
    assert client.get("/api/me", headers=headers).status_code == 200


def test_password_storage_failure_preserves_hash_version_and_valid_session(
    me_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = me_app
    engine: Engine = application.state.engine
    headers = _headers(settings)

    def fail_password_update(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if "UPDATE sys_user " in statement:
            raise sqlite3.OperationalError("injected credential storage failure")

    event.listen(engine, "before_cursor_execute", fail_password_update)
    try:
        response = client.put("/api/me/password", headers=headers, json=_password_body())
    finally:
        event.remove(engine, "before_cursor_execute", fail_password_update)
    assert response.status_code == response.json()["code"] == 500
    assert "injected" not in response.text
    with Session(engine) as session:
        user = session.get(User, 3)
        assert user is not None and user.auth_version == 1
        assert bcrypt.checkpw(_PASSWORD.encode(), user.password.encode())
    assert client.get("/api/me", headers=headers).status_code == 200


def test_openapi_exposes_real_me_operations_and_only_400_validation_errors(
    me_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = me_app
    paths = client.get("/openapi.json").json()["paths"]
    for path, method in (
        ("/api/me/profile", "get"),
        ("/api/me/profile", "patch"),
        ("/api/me/store", "get"),
        ("/api/me/store-relations", "get"),
        ("/api/me/password", "put"),
    ):
        operation = paths[path][method]
        assert "200" in operation["responses"]
        assert "400" in operation["responses"] and "422" not in operation["responses"]


@pytest.mark.parametrize(("hour", "expected"), [(15, 400), (16, 200)])
def test_birthday_uses_shanghai_date_across_utc_midnight_boundary(
    me_app: tuple[TestClient, FastAPI],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    hour: int,
    expected: int,
) -> None:
    import app.schemas.profile as profile_schemas

    instant = datetime(2026, 11, 28, hour, 5, tzinfo=UTC)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> FrozenDatetime:
            return cls.fromtimestamp(instant.timestamp(), tz=tz)

    monkeypatch.setattr(profile_schemas, "datetime", FrozenDatetime)
    client, _ = me_app
    response = client.patch(
        "/api/me/profile", headers=_headers(settings), json={"birthday": "2026-11-29"}
    )
    assert response.status_code == response.json()["code"] == expected
