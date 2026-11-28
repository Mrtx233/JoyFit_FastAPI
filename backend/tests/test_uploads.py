"""正式临时文件 SQLite、真实图片字节及生产 HTTP 路由的上传验收。"""

from __future__ import annotations

import errno
import io
import random
import tempfile
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import bcrypt
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image, PngImagePlugin
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import get_write_session
from app.main import create_app
from app.models import Permission, RolePermission, TokenRevocation, User, UserProfile
from app.services.auth import token_digest

_MAX_FILE_BYTES = 5 * 1024 * 1024
_UPLOAD = "/api/uploads/images"


def _image(
    format_name: str = "PNG", size: tuple[int, int] = (32, 24), *, metadata: bool = False
) -> bytes:
    image = Image.new("RGB", size, color=(32, 64, 128))
    buffer = io.BytesIO()
    if metadata and format_name == "PNG":
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "Synthetic private image metadata")
        image.save(buffer, format=format_name, pnginfo=info)
    elif metadata:
        exif = Image.Exif()
        exif[270] = "Synthetic private image metadata"
        image.save(buffer, format=format_name, exif=exif)
    else:
        image.save(buffer, format=format_name)
    image.close()
    return buffer.getvalue()


def _token(settings: Settings, user_id: int = 3) -> str:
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
            "authVersion": 1,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def _headers(settings: Settings, user_id: int = 3) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(settings, user_id)}"}


@pytest.fixture
def upload_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    # 仅用于合成账号；本文件不经登录取得Token，也不更改生产BCrypt参数。
    password_hash = bcrypt.hashpw(b"Synthetic upload fixture", bcrypt.gensalt(rounds=4)).decode()
    with Session(engine) as session:
        session.add_all(
            User(
                user_id=user_id,
                role_id=role_id,
                username=f"UploadFixture{user_id}",
                password=password_hash,
                status=1,
                auth_version=1,
            )
            for user_id, role_id in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 3))
        )
        session.commit()
    engine.dispose()
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _upload(
    client: TestClient,
    settings: Settings,
    payload: bytes | None = None,
    *,
    user_id: int = 3,
    filename: str = "synthetic.png",
    content_type: str = "image/png",
) -> Response:
    return cast(
        Response,
        client.post(
            _UPLOAD,
            headers=_headers(settings, user_id),
            files={"file": (filename, _image() if payload is None else payload, content_type)},
        ),
    )


def _assert_error(response: Response, status: int) -> None:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "data", "timestamp"}
    assert body["code"] == status
    assert body["message"]
    for private_marker in ("Authorization", "Bearer ", "$2b$", "Synthetic upload fixture"):
        assert private_marker not in response.text


def _files(settings: Settings) -> set[str]:
    return {path.name for path in settings.avatar_dir.iterdir() if path.is_file()}


def _replace_grants(application: FastAPI, role_id: int, codes: set[str]) -> None:
    with Session(application.state.engine) as session:
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        permissions = list(
            session.scalars(select(Permission).where(Permission.permission_code.in_(codes)))
        )
        assert {permission.permission_code for permission in permissions} == codes
        session.add_all(
            RolePermission(role_id=role_id, permission_id=permission.id)
            for permission in permissions
        )
        session.commit()


@pytest.mark.parametrize("user_id", [1, 2, 3, 4])
def test_each_role_uploads_without_implicitly_binding_a_profile(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int
) -> None:
    client, application = upload_app
    response = _upload(client, settings, user_id=user_id)
    assert response.status_code == response.json()["code"] == 200
    data = response.json()["data"]
    assert set(data) == {"imageId", "url", "contentType", "width", "height", "size"}
    assert data["url"] == f"/uploads/avatar/{data['imageId']}"
    assert data["imageId"].endswith(".png")
    assert data["imageId"] != "synthetic.png"
    assert data["contentType"] == "image/png"
    assert (data["width"], data["height"]) == (32, 24)
    assert data["size"] == (settings.avatar_dir / data["imageId"]).stat().st_size
    with Session(application.state.engine) as session:
        assert session.scalar(select(UserProfile).where(UserProfile.user_id == user_id)) is None


def test_upload_requires_authentication_and_the_dedicated_grant(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = upload_app
    _assert_error(client.post(_UPLOAD, files={"file": ("x.png", _image(), "image/png")}), 401)
    _replace_grants(application, 3, {"profile:all", "profile:update"})
    _assert_error(_upload(client, settings), 403)
    assert not _files(settings)
    _replace_grants(application, 3, {"profile:upload"})
    assert _upload(client, settings).status_code == 200
    _assert_error(client.get("/api/me/profile", headers=_headers(settings)), 403)


@pytest.mark.parametrize("format_name", ["PNG", "JPEG"])
@pytest.mark.parametrize("mime", ["text/html", "application/octet-stream", "image/gif"])
def test_image_content_decides_type_and_server_filename(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, format_name: str, mime: str
) -> None:
    client, _ = upload_app
    response = _upload(
        client, settings, _image(format_name), filename="../../client-name.svg", content_type=mime
    )
    assert response.status_code == 200
    data = response.json()["data"]
    expected_mime = "image/png" if format_name == "PNG" else "image/jpeg"
    assert data["contentType"] == expected_mime
    assert "/" not in data["imageId"] and "\\" not in data["imageId"]
    assert "client-name" not in data["imageId"]
    fetched = client.get(data["url"])
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == expected_mime
    with Image.open(io.BytesIO(fetched.content)) as image:
        image.load()
        assert image.format == format_name and image.size == (32, 24)


@pytest.mark.parametrize("format_name", ["PNG", "JPEG"])
def test_reencoding_removes_nonessential_private_metadata(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, format_name: str
) -> None:
    client, _ = upload_app
    original = _image(format_name, metadata=True)
    response = _upload(client, settings, original)
    assert response.status_code == 200
    fetched = client.get(response.json()["data"]["url"])
    assert b"Synthetic private image metadata" not in fetched.content
    assert fetched.content != original
    with Image.open(io.BytesIO(fetched.content)) as image:
        assert not image.getexif()
        assert "Comment" not in image.info


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html><script>synthetic()</script></html>",
        b'<svg xmlns="http://www.w3.org/2000/svg"/>',
        b"\x89PNG\r\n\x1a\ninvalid",
        _image("PNG")[:40],
        _image("GIF"),
        _image("WEBP"),
    ],
    ids=["empty", "html", "svg", "fake-png", "truncated-png", "gif", "webp"],
)
def test_invalid_or_disallowed_real_content_is_415_without_partial_files(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, content: bytes
) -> None:
    client, _ = upload_app
    before = _files(settings)
    _assert_error(_upload(client, settings, content), 415)
    assert _files(settings) == before


@pytest.mark.parametrize("size", [(4097, 1), (1, 4097), (4001, 4000), (4096, 4096)])
def test_oversize_dimensions_and_pixels_are_400(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, size: tuple[int, int]
) -> None:
    client, _ = upload_app
    _assert_error(_upload(client, settings, _image(size=size)), 400)
    assert not _files(settings)


@pytest.mark.parametrize("size", [(4096, 1), (1, 4096), (4000, 4000)])
def test_exact_dimension_and_pixel_boundaries_are_accepted(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, size: tuple[int, int]
) -> None:
    client, _ = upload_app
    response = _upload(client, settings, _image(size=size))
    assert response.status_code == 200
    assert (response.json()["data"]["width"], response.json()["data"]["height"]) == size


def test_original_file_5mib_boundary_is_accepted_then_reencoded(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    original = _image()
    original += b"x" * (_MAX_FILE_BYTES - len(original))
    response = _upload(client, settings, original)
    assert response.status_code == 200
    assert response.json()["data"]["size"] < 1024
    _assert_error(_upload(client, settings, original + b"x"), 413)
    assert len(_files(settings)) == 1


def test_valid_jpeg_with_reencoded_output_over_5mib_is_413_and_does_not_use_quota(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    settings.upload_daily_limit = 1
    size = (4096, 3906)
    # 确定性合成噪声，低质量JPEG输入约3.7MiB；生产重编码结果超过5MiB。
    with Image.frombytes("RGB", size, random.Random(90).randbytes(size[0] * size[1] * 3)) as image:
        source = io.BytesIO()
        image.save(source, format="JPEG", quality=25)
    payload = source.getvalue()
    assert len(payload) < _MAX_FILE_BYTES
    _assert_error(_upload(client, settings, payload), 413)
    assert not _files(settings)
    assert _upload(client, settings).status_code == 200


def test_exif_orientation_is_applied_before_private_metadata_is_removed(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    source = io.BytesIO()
    with Image.new("RGB", (32, 24), color="white") as image:
        exif = Image.Exif()
        exif[274] = 6
        image.save(source, format="JPEG", exif=exif)
    response = _upload(client, settings, source.getvalue())
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["width"], data["height"]) == (24, 32)
    with Image.open(io.BytesIO(client.get(data["url"]).content)) as image:
        assert image.size == (24, 32) and not image.getexif()


@pytest.mark.parametrize("kind", ["missing", "wrong-name", "duplicate", "extra-text", "extra-file"])
def test_multipart_accepts_exactly_one_file_field(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, _ = upload_app
    if kind == "missing":
        response = client.post(
            _UPLOAD, headers=_headers(settings), files={"note": (None, "synthetic")}
        )
    elif kind == "wrong-name":
        response = client.post(
            _UPLOAD, headers=_headers(settings), files={"image": ("x.png", _image(), "image/png")}
        )
    elif kind == "duplicate":
        response = client.post(
            _UPLOAD,
            headers=_headers(settings),
            files=[("file", ("a.png", _image(), "image/png")), ("file", ("b.png", _image()))],
        )
    elif kind == "extra-text":
        response = client.post(
            _UPLOAD,
            headers=_headers(settings),
            data={"userId": "5"},
            files={"file": ("x.png", _image(), "image/png")},
        )
    else:
        response = client.post(
            _UPLOAD,
            headers=_headers(settings),
            files={"file": ("x.png", _image()), "extra": ("b.png", _image())},
        )
    _assert_error(response, 400)
    assert not _files(settings)


@pytest.mark.parametrize("content_length", [None, "1"])
def test_total_request_body_is_bounded_even_without_an_honest_content_length(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, content_length: str | None
) -> None:
    client, _ = upload_app
    headers = {**_headers(settings), "Content-Type": "multipart/form-data; boundary=synthetic"}
    if content_length is not None:
        headers["Content-Length"] = content_length
    payload = b"x" * (_MAX_FILE_BYTES + 65536 + 1)
    response = client.post(_UPLOAD, headers=headers, content=iter([payload]))
    _assert_error(response, 413)
    assert not _files(settings)


@pytest.mark.parametrize("prefix", ["/avatar/", "/uploads/avatar/"])
@pytest.mark.parametrize("format_name", ["PNG", "JPEG"])
def test_both_public_read_aliases_get_head_and_conditional_get(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, prefix: str, format_name: str
) -> None:
    client, _ = upload_app
    response = _upload(client, settings, _image(format_name))
    assert response.status_code == 200
    data = response.json()["data"]
    url = prefix + data["imageId"]
    fetched = client.get(url)
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == data["contentType"]
    assert int(fetched.headers["content-length"]) == len(fetched.content) == data["size"]
    assert fetched.headers["x-content-type-options"] == "nosniff"
    assert fetched.headers.get("etag")
    head = client.head(url)
    assert head.status_code == 200 and head.content == b""
    assert head.headers["content-type"] == fetched.headers["content-type"]
    assert head.headers["content-length"] == fetched.headers["content-length"]
    conditional = client.get(url, headers={"If-None-Match": fetched.headers["etag"]})
    assert conditional.status_code == 304 and conditional.content == b""


@pytest.mark.parametrize("prefix", ["/avatar/", "/uploads/avatar/"])
@pytest.mark.parametrize("name", ["missing.png", ".upload.lock", "unknown.svg", "fake.png"])
def test_missing_hidden_unknown_and_fake_images_return_real_404(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, prefix: str, name: str
) -> None:
    client, _ = upload_app
    if name != "missing.png":
        (settings.avatar_dir / name).write_bytes(
            b"<svg>synthetic</svg>" if name == "fake.png" else _image()
        )
    _assert_error(client.get(prefix + name), 404)
    head = client.head(prefix + name)
    assert head.status_code == 404 and head.content == b""


@pytest.mark.parametrize("prefix", ["/avatar/", "/uploads/avatar/"])
def test_public_legacy_png_and_jpeg_files_are_readable_without_upload_records(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, prefix: str
) -> None:
    client, _ = upload_app
    for filename, format_name in (("legacy-file.png", "PNG"), ("legacy-file.jpg", "JPEG")):
        payload = _image(format_name)
        (settings.avatar_dir / filename).write_bytes(payload)
        response = client.get(prefix + filename)
        assert response.status_code == 200 and response.content == payload


@pytest.mark.parametrize(
    "suffix",
    ["%2e%2e/data/joyfit.db", "%2e%2e%2fsecret.png", "%2e%2e%5csecret.png", "nested/a.png"],
)
def test_encoded_and_nested_paths_cannot_read_outside_the_image_directory(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, suffix: str
) -> None:
    client, _ = upload_app
    (settings.avatar_dir.parent / "secret.png").write_bytes(_image())
    _assert_error(client.get("/uploads/avatar/" + suffix), 404)


def test_image_symlink_cannot_escape_or_serve_even_a_valid_image(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    outside = settings.runtime_dir / "outside.png"
    outside.write_bytes(_image())
    link = settings.avatar_dir / "symlink.png"
    try:
        link.symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"当前操作系统不允许创建测试符号链接: {exc.__class__.__name__}")
    _assert_error(client.get("/uploads/avatar/symlink.png"), 404)


def test_uploaded_image_binding_requires_persisted_owner_and_profile_write_permission(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    response = _upload(client, settings)
    assert response.status_code == 200
    url = response.json()["data"]["url"]
    _assert_error(
        client.patch("/api/me/profile", headers=_headers(settings, 5), json={"avatarUrl": url}),
        403,
    )
    # 上传后尚未绑定；新建整个应用/连接池后首次绑定必须由持久归属证明。
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(url).status_code == 200
        saved = restarted.patch(
            "/api/me/profile", headers=_headers(settings), json={"avatarUrl": url}
        )
        assert saved.status_code == 200
        assert saved.json()["data"]["profile"]["avatarUrl"] == url
        _assert_error(
            restarted.patch(
                "/api/me/profile", headers=_headers(settings, 5), json={"avatarUrl": url}
            ),
            403,
        )


def test_upload_grant_does_not_authorize_profile_binding(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, application = upload_app
    _replace_grants(application, 3, {"profile:upload"})
    response = _upload(client, settings)
    assert response.status_code == 200
    _assert_error(
        client.patch(
            "/api/me/profile",
            headers=_headers(settings),
            json={"avatarUrl": response.json()["data"]["url"]},
        ),
        403,
    )


def test_untracked_public_file_cannot_be_newly_bound_as_an_avatar(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    (settings.avatar_dir / "legacy-unowned.png").write_bytes(_image())
    url = "/uploads/avatar/legacy-unowned.png"
    assert client.get(url).status_code == 200
    _assert_error(
        client.patch("/api/me/profile", headers=_headers(settings), json={"avatarUrl": url}),
        403,
    )


def test_daily_quota_is_per_user_persists_across_app_recreation_and_has_retry_after(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    settings.upload_daily_limit = 1
    assert _upload(client, settings).status_code == 200
    response = _upload(client, settings)
    _assert_error(response, 429)
    assert 1 <= int(response.headers["retry-after"]) <= 86400
    assert _upload(client, settings, user_id=5).status_code == 200
    with TestClient(create_app(settings)) as restarted:
        _assert_error(_upload(restarted, settings), 429)
    assert len(_files(settings)) == 2


@pytest.mark.parametrize("quota", ["bytes", "files"])
def test_directory_quota_counts_existing_legacy_files_and_survives_restart(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, quota: str
) -> None:
    client, _ = upload_app
    legacy = _image()
    (settings.avatar_dir / "legacy-counted.png").write_bytes(legacy)
    if quota == "bytes":
        settings.upload_max_bytes = len(legacy)
    else:
        settings.upload_max_files = 1
    before = _files(settings)
    _assert_error(_upload(client, settings), 507)
    with TestClient(create_app(settings)) as restarted:
        _assert_error(_upload(restarted, settings), 507)
    assert _files(settings) == before
    assert (settings.avatar_dir / "legacy-counted.png").read_bytes() == legacy


def test_rejected_upload_does_not_consume_a_daily_success_slot(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    settings.upload_daily_limit = 1
    _assert_error(_upload(client, settings, b"invalid image"), 415)
    assert _upload(client, settings).status_code == 200
    _assert_error(_upload(client, settings), 429)


def test_removing_a_published_file_does_not_reset_the_persisted_daily_count(
    upload_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = upload_app
    settings.upload_daily_limit = 1
    response = _upload(client, settings)
    assert response.status_code == 200
    (settings.avatar_dir / response.json()["data"]["imageId"]).unlink()
    with TestClient(create_app(settings)) as restarted:
        _assert_error(_upload(restarted, settings), 429)
    assert not _files(settings)


@pytest.mark.parametrize("change", ["permission", "disabled", "version", "revoked"])
def test_upload_rechecks_identity_and_grant_inside_the_write_transaction(
    upload_app: tuple[TestClient, FastAPI], settings: Settings, change: str
) -> None:
    client, application = upload_app
    token = _token(settings)

    def mutate_then_open_write_session() -> Iterator[Session]:
        with Session(application.state.engine) as mutator:
            user = mutator.get(User, 3)
            assert user is not None
            if change == "permission":
                mutator.execute(delete(RolePermission).where(RolePermission.role_id == 3))
            elif change == "disabled":
                user.status = 0
            elif change == "version":
                user.auth_version += 1
            else:
                mutator.add(
                    TokenRevocation(
                        token_hash=token_digest(token),
                        expires_at=datetime.now(UTC) + timedelta(minutes=10),
                    )
                )
            mutator.commit()
        with Session(application.state.engine) as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_open_write_session
    response = client.post(
        _UPLOAD,
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("synthetic.png", _image(), "image/png")},
    )
    _assert_error(response, 403 if change == "permission" else 401)
    assert not _files(settings)


def test_upload_openapi_exposes_real_multipart_schema_and_validation_400(
    upload_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = upload_app
    schema: dict[str, Any] = client.get("/openapi.json").json()
    operation = schema["paths"][_UPLOAD]["post"]
    assert "400" in operation["responses"] and "422" not in operation["responses"]
    assert "multipart/form-data" in operation["requestBody"]["content"]
    for path in ("/avatar/{imageId}", "/uploads/avatar/{imageId}"):
        assert {"get", "head"}.issubset(schema["paths"][path])


@pytest.mark.parametrize("outcome", ["success", "invalid-image", "extra-field", "duplicate-file"])
def test_real_multipart_spool_is_closed_on_success_and_all_rejection_paths(
    upload_app: tuple[TestClient, FastAPI],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    client, _ = upload_app
    spools: list[tempfile.SpooledTemporaryFile[bytes]] = []

    def tracked_spool(max_size: int) -> tempfile.SpooledTemporaryFile[bytes]:
        # 生命周期交给真实multipart解析器，本测试验证解析器完成关闭。
        spool: tempfile.SpooledTemporaryFile[bytes] = tempfile.SpooledTemporaryFile(  # noqa: SIM115
            max_size=max_size
        )
        spools.append(spool)
        return spool

    monkeypatch.setattr("starlette.formparsers.SpooledTemporaryFile", tracked_spool)
    if outcome == "success":
        response = _upload(client, settings)
        assert response.status_code == 200
    elif outcome == "invalid-image":
        _assert_error(_upload(client, settings, b"invalid synthetic image"), 415)
    elif outcome == "extra-field":
        response = client.post(
            _UPLOAD,
            headers=_headers(settings),
            files=[("file", ("valid.png", _image())), ("extra", (None, "forbidden"))],
        )
        _assert_error(response, 400)
    else:
        response = client.post(
            _UPLOAD,
            headers=_headers(settings),
            files=[("file", ("first.png", _image())), ("file", ("second.png", _image()))],
        )
        _assert_error(response, 400)
    assert spools and all(spool.closed for spool in spools)
    if outcome != "success":
        assert not _files(settings)


@pytest.mark.parametrize(
    ("error_number", "expected_status"),
    [(errno.ENOSPC, 507), (errno.EDQUOT, 507), (errno.EIO, 503)],
)
def test_multipart_spool_rollover_failure_maps_storage_error_and_closes_the_file(
    upload_app: tuple[TestClient, FastAPI],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    error_number: int,
    expected_status: int,
) -> None:
    client, _ = upload_app
    settings.upload_daily_limit = 1
    spools: list[tempfile.SpooledTemporaryFile[bytes]] = []

    with monkeypatch.context() as spool_patch:

        def tracked_spool(max_size: int) -> tempfile.SpooledTemporaryFile[bytes]:
            # 生命周期交给真实multipart解析器，不能在factory返回前关闭。
            spool: tempfile.SpooledTemporaryFile[bytes] = tempfile.SpooledTemporaryFile(  # noqa: SIM115
                max_size=max_size
            )
            spools.append(spool)

            def fail_rollover() -> None:
                raise OSError(error_number, "Synthetic spool failure")

            spool_patch.setattr(spool, "rollover", fail_rollover)
            return spool

        spool_patch.setattr("starlette.formparsers.SpooledTemporaryFile", tracked_spool)
        # 真实表单文件跨过Starlette的1MiB内存阈值，故障发生于磁盘spool阶段。
        source = _image()
        source += b"x" * (1024 * 1024 + 1 - len(source))
        _assert_error(_upload(client, settings, source), expected_status)
        assert spools and all(spool.closed for spool in spools)
        assert not _files(settings)
    # 解析失败未计入成功配额，恢复实际spool后同日仍能完成一次上传。
    assert _upload(client, settings).status_code == 200


def test_upload_configuration_defaults_match_the_frozen_contract(settings: Settings) -> None:
    assert settings.upload_daily_limit == 50
    assert settings.upload_max_bytes == 1024**3
    assert settings.upload_max_files == 20000
    assert settings.upload_lock_timeout_seconds == 5


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("upload_daily_limit", 0),
        ("upload_daily_limit", -1),
        ("upload_max_bytes", 0),
        ("upload_max_files", 0),
        ("upload_lock_timeout_seconds", 0),
        ("upload_lock_timeout_seconds", float("inf")),
        ("upload_lock_timeout_seconds", float("nan")),
    ],
)
def test_invalid_upload_quota_configuration_is_rejected(
    settings: Settings, field: str, invalid: float
) -> None:
    values = settings.model_dump()
    values[field] = invalid
    with pytest.raises(ValidationError):
        Settings.model_validate(values)
