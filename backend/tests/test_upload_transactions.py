"""真实文件SQLite、独立进程配额竞争、发布/提交异常及崩溃恢复。"""

from __future__ import annotations

import io
import multiprocessing
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import bcrypt
import jwt
import pytest
from PIL import Image
from sqlalchemy import Engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiError
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory
from app.models import UploadedImage, User
from app.services.image_storage import decode_image, directory_usage, publish_image
from app.services.uploads import store_uploaded_image


def _png() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (12, 8), "#3160a0").save(output, "PNG")
    return output.getvalue()


def _token(settings: Settings, user_id: int = 1) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


@pytest.fixture
def upload_database(settings: Settings) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    settings.create_runtime_directories()
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session:
        session.add_all(
            [
                User(
                    user_id=i,
                    role_id=3,
                    username=f"UploadWriter{i}",
                    username_key=f"uploadwriter{i}",
                    status=1,
                    auth_version=1,
                    password=bcrypt.hashpw(b"Synthetic upload fixture", bcrypt.gensalt(4)).decode(),
                )
                for i in (1, 2)
            ]
        )
        session.commit()
    yield engine, factory
    engine.dispose()


def _process_upload(settings: Settings, token: str, barrier: Any, results: Any) -> None:
    engine = create_sqlite_engine(settings.database_path)
    try:
        with create_session_factory(engine)() as session:
            barrier.wait(timeout=15)
            try:
                store_uploaded_image(session, token, settings, io.BytesIO(_png()))
                results.put(200)
            except ApiError as error:
                results.put(error.status_code)
    finally:
        engine.dispose()


@pytest.mark.parametrize("quota", ["daily", "files", "bytes"])
def test_independent_processes_serialize_real_directory_and_daily_quotas(
    settings: Settings, upload_database: tuple[Engine, sessionmaker[Session]], quota: str
) -> None:
    _, factory = upload_database
    expected = 429 if quota == "daily" else 507
    if quota == "daily":
        settings.upload_daily_limit = 1
    elif quota == "files":
        settings.upload_max_files = 1
    else:
        settings.upload_max_bytes = len(decode_image(io.BytesIO(_png())).data)
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    results = context.Queue()
    processes = [
        context.Process(
            target=_process_upload,
            args=(
                settings,
                _token(settings, 1 if quota == "daily" else i),
                barrier,
                results,
            ),
        )
        for i in (1, 2)
    ]
    try:
        for process in processes:
            process.start()
        statuses = [results.get(timeout=25) for _ in processes]
        for process in processes:
            process.join(timeout=10)
            assert process.exitcode == 0
        assert sorted(statuses) == [200, expected]
        with factory() as session:
            rows = list(session.scalars(select(UploadedImage)))
            assert len(rows) == 1
            assert (settings.avatar_dir / rows[0].image_id).stat().st_size == rows[0].size_bytes
        assert directory_usage(settings.avatar_dir)[1] == 1
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=10)
        results.close()


@pytest.mark.parametrize("failure", ["publish", "commit", "response"])
def test_upload_failure_rolls_back_metadata_and_cleans_only_its_own_file(
    settings: Settings,
    upload_database: tuple[Engine, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    engine, factory = upload_database
    legacy = settings.avatar_dir / "legacy.png"
    legacy.write_bytes(_png())

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("synthetic upload failure")

    if failure == "publish":
        monkeypatch.setattr("app.services.uploads.publish_image", fail)
    elif failure == "response":
        monkeypatch.setattr("app.services.uploads.UploadImage.model_validate", fail)
    else:
        event.listen(engine, "commit", fail)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic upload failure"):
            store_uploaded_image(session, _token(settings), settings, io.BytesIO(_png()))
    finally:
        if failure == "commit":
            event.remove(engine, "commit", fail)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(UploadedImage)) == 0
    assert list(settings.avatar_dir.iterdir()) == [legacy]
    assert legacy.read_bytes() == _png()


def test_unknown_commit_result_preserves_committed_file_and_daily_charge(
    settings: Settings, upload_database: tuple[Engine, sessionmaker[Session]]
) -> None:
    _, factory = upload_database

    def after_commit(session: Session) -> None:
        raise RuntimeError("synthetic failure after actual commit")

    with factory() as session:
        event.listen(session, "after_commit", after_commit)
        with pytest.raises(RuntimeError, match="after actual commit"):
            store_uploaded_image(session, _token(settings), settings, io.BytesIO(_png()))
    with factory() as session:
        row = session.scalar(select(UploadedImage))
        assert row is not None
        assert (settings.avatar_dir / row.image_id).is_file()
    settings.upload_daily_limit = 1
    with factory() as session, pytest.raises(ApiError) as caught:
        store_uploaded_image(session, _token(settings), settings, io.BytesIO(_png()))
    assert caught.value.status_code == 429


def _crash_after_publication(settings: Settings, token: str) -> None:
    import app.services.uploads as uploads

    def publish_then_crash(avatar_dir: Any, image_id: str, data: bytes) -> None:
        publish_image(avatar_dir, image_id, data)
        os._exit(73)

    engine = create_sqlite_engine(settings.database_path)
    with (
        patch("app.services.uploads.publish_image", publish_then_crash),
        create_session_factory(engine)() as session,
    ):
        uploads.store_uploaded_image(session, token, settings, io.BytesIO(_png()))


def test_process_crash_orphan_is_counted_after_restart_and_has_no_binding_proof(
    settings: Settings, upload_database: tuple[Engine, sessionmaker[Session]]
) -> None:
    _, factory = upload_database
    context = multiprocessing.get_context("spawn")
    process = context.Process(target=_crash_after_publication, args=(settings, _token(settings)))
    process.start()
    process.join(timeout=20)
    try:
        assert process.exitcode == 73
        assert directory_usage(settings.avatar_dir)[1] == 1
        with factory() as session:
            assert session.scalar(select(func.count()).select_from(UploadedImage)) == 0
        settings.upload_max_files = 1
        with factory() as session, pytest.raises(ApiError) as caught:
            store_uploaded_image(session, _token(settings), settings, io.BytesIO(_png()))
        assert caught.value.status_code == 507
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=10)
