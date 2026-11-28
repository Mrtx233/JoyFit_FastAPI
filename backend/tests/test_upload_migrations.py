"""正式0003文件库的上传归属约束、升级原子性与UTC日计量。"""

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import IntegrityError, StatementError

from app.db.engine import create_sqlite_engine
from app.db.migrations import build_alembic_config, migrate_database
from app.db.session import create_session_factory
from app.models import UploadedImage
from app.repositories.uploads import daily_upload_count, uploaded_image

IMAGE_ID = "a" * 32 + ".png"


def _populate_existing_user(path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("INSERT INTO sys_role VALUES (3,'USER','合成上传角色')")
        for user_id in (91, 92):
            connection.execute(
                "INSERT INTO sys_user (user_id,role_id,username,username_key,password) "
                "VALUES (?,3,?,?,'合成不可登录散列')",
                (user_id, f"upload{user_id}", f"upload{user_id}"),
            )


@pytest.fixture
def upload_engine(tmp_path: Path) -> Iterator[Engine]:
    path = tmp_path / "uploads.db"
    migrate_database(path)
    _populate_existing_user(path)
    engine = create_sqlite_engine(path)
    try:
        yield engine
    finally:
        engine.dispose()


def _valid_upload(**changes: object) -> dict[str, object]:
    return {
        "image_id": IMAGE_ID,
        "user_id": 91,
        "content_type": "image/png",
        "width": 1,
        "height": 1,
        "size_bytes": 70,
        "created_at": "2026-11-28 23:59:59.999999",
        **changes,
    }


def test_upgrade_from_0002_preserves_users_and_existing_batch(tmp_path: Path) -> None:
    path = tmp_path / "existing.db"
    migrate_database(path, "0002")
    _populate_existing_user(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO sys_data_batch (kind,batch_key,source_digest,manifest_json) "
            "VALUES ('catalog','preserve',?,'{}')",
            ("a" * 64,),
        )
        users = connection.execute("SELECT * FROM sys_user ORDER BY user_id").fetchall()
        batches = connection.execute("SELECT * FROM sys_data_batch").fetchall()
    migrate_database(path)
    migrate_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT * FROM sys_user ORDER BY user_id").fetchall() == users
        assert connection.execute("SELECT * FROM sys_data_batch").fetchall() == batches
        assert connection.execute("SELECT * FROM sys_uploaded_image").fetchall() == []
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0003",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    engine = create_sqlite_engine(path)
    try:
        columns = inspect(engine).get_columns("sys_uploaded_image")
        assert {column["name"] for column in columns} == {
            "image_id",
            "user_id",
            "content_type",
            "width",
            "height",
            "size_bytes",
            "created_at",
        }
        assert inspect(engine).get_pk_constraint("sys_uploaded_image")["constrained_columns"] == [
            "image_id"
        ]
        assert any(
            index["column_names"] == ["user_id", "created_at"]
            for index in inspect(engine).get_indexes("sys_uploaded_image")
        )
    finally:
        engine.dispose()


def test_failed_upload_migration_preserves_0002_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "interrupted.db"
    migrate_database(path, "0002")
    _populate_existing_user(path)
    original_run = MigrationContext.run_migrations

    def fail_after_upload_ddl(context: MigrationContext, **kwargs: Any) -> None:
        original_run(context, **kwargs)
        raise RuntimeError("合成0003迁移失败")

    with monkeypatch.context() as isolated_patch:
        isolated_patch.setattr(MigrationContext, "run_migrations", fail_after_upload_ddl)
        with pytest.raises(RuntimeError, match="合成0003迁移失败"):
            migrate_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002",)
        assert connection.execute("SELECT count(*) FROM sys_user").fetchone() == (2,)
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name='sys_uploaded_image'"
            ).fetchall()
            == []
        )
    migrate_database(path)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("image_id", "../" + "a" * 32 + ".png"),
        ("image_id", "A" * 32 + ".png"),
        ("image_id", "g" * 32 + ".png"),
        ("image_id", "a" * 31 + ".png"),
        ("image_id", "a" * 32 + ".svg"),
        ("image_id", IMAGE_ID + "\x00hidden"),
        ("image_id", IMAGE_ID.encode()),
        ("user_id", 0),
        ("user_id", 91.5),
        ("content_type", "image/jpeg"),
        ("content_type", "image/svg+xml"),
        ("width", 0),
        ("width", 4097),
        ("width", 1.5),
        ("height", 0),
        ("height", 4097),
        ("height", 1.5),
        ("size_bytes", 0),
        ("size_bytes", 5242881),
        ("size_bytes", 70.5),
        ("created_at", "2026-02-30 12:00:00.000000"),
        ("created_at", "2026-11-28 24:00:00.000000"),
        ("created_at", "2026-11-28 12:00:00.00000x"),
        ("created_at", "2026-11-28 12:00:00.000000+08:00"),
    ],
)
def test_real_upload_table_rejects_invalid_raw_sql(
    upload_engine: Engine, column: str, value: object
) -> None:
    values = _valid_upload(**{column: value})
    with upload_engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.exec_driver_sql(
                "INSERT INTO sys_uploaded_image "
                "(image_id,user_id,content_type,width,height,size_bytes,created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                tuple(values.values()),
            )
        assert (
            connection.exec_driver_sql("SELECT count(*) FROM sys_uploaded_image").scalar_one() == 0
        )


def test_upload_pixel_limit_rejects_valid_edges_with_excess_area(upload_engine: Engine) -> None:
    with upload_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql(
            "INSERT INTO sys_uploaded_image "
            "(image_id,user_id,content_type,width,height,size_bytes) "
            "VALUES (?,91,'image/png',4096,4096,70)",
            (IMAGE_ID,),
        )


def test_upload_foreign_key_and_restrict_user_deletion(upload_engine: Engine) -> None:
    with upload_engine.begin() as connection:
        with pytest.raises(IntegrityError, match="FOREIGN KEY"):
            connection.exec_driver_sql(
                "INSERT INTO sys_uploaded_image "
                "(image_id,user_id,content_type,width,height,size_bytes) "
                "VALUES (?,999,'image/png',1,1,70)",
                (IMAGE_ID,),
            )
        connection.exec_driver_sql(
            "INSERT INTO sys_uploaded_image "
            "(image_id,user_id,content_type,width,height,size_bytes) "
            "VALUES (?,91,'image/png',1,1,70)",
            (IMAGE_ID,),
        )
        with pytest.raises(IntegrityError, match="FOREIGN KEY"):
            connection.exec_driver_sql("DELETE FROM sys_user WHERE user_id=91")
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []


def test_persistent_upload_count_is_per_user_and_half_open_utc_day(upload_engine: Engine) -> None:
    start = datetime(2026, 11, 28, tzinfo=UTC)
    end = start + timedelta(days=1)
    factory = create_session_factory(upload_engine)
    with factory() as session:
        for index, (user_id, created_at) in enumerate(
            (
                (91, start - timedelta(microseconds=1)),
                (91, start),
                (91, end - timedelta(microseconds=1)),
                (91, end),
                (92, start),
            )
        ):
            session.add(
                UploadedImage(
                    image_id=f"{index:032x}.png",
                    user_id=user_id,
                    content_type="image/png",
                    width=4000,
                    height=4000,
                    size_bytes=5242880,
                    created_at=created_at,
                )
            )
        session.commit()
    # 重建独立Session读取持久记录；计数不是进程内存或SQLite DATE本地时区。
    with factory() as session:
        assert daily_upload_count(session, 91, start, end) == 2
        assert daily_upload_count(session, 92, start, end) == 1
        assert daily_upload_count(session, 91, end, end + timedelta(days=1)) == 1
        image = uploaded_image(session, "0" * 32 + ".png")
        assert image is not None
        assert image.user_id == 91 and image.created_at == start - timedelta(microseconds=1)
        assert image.created_at.tzinfo is UTC
        assert uploaded_image(session, "f" * 32 + ".png") is None
        assert session.scalar(select(UploadedImage.size_bytes).limit(1)) == 5242880


def test_upload_repository_never_commits_and_utc_type_rejects_naive(
    upload_engine: Engine,
) -> None:
    factory = create_session_factory(upload_engine)
    with factory() as session:
        session.add(
            UploadedImage(
                image_id=IMAGE_ID,
                user_id=91,
                content_type="image/png",
                width=1,
                height=1,
                size_bytes=70,
                created_at=datetime(2026, 11, 28, tzinfo=UTC),
            )
        )
        session.flush()
        assert uploaded_image(session, IMAGE_ID) is not None
        assert (
            daily_upload_count(
                session, 91, datetime(2026, 11, 28, tzinfo=UTC), datetime(2026, 11, 29, tzinfo=UTC)
            )
            == 1
        )
    with factory() as session:
        assert uploaded_image(session, IMAGE_ID) is None
        session.add(
            UploadedImage(
                image_id=IMAGE_ID,
                user_id=91,
                content_type="image/png",
                width=1,
                height=1,
                size_bytes=70,
                created_at=datetime(2026, 11, 28),
            )
        )
        with pytest.raises(StatementError, match="审计及会话时间必须明确时区"):
            session.flush()


def test_0003_downgrade_and_reupgrade_leave_existing_users(tmp_path: Path) -> None:
    path = tmp_path / "roundtrip.db"
    migrate_database(path)
    _populate_existing_user(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO sys_uploaded_image "
            "(image_id,user_id,content_type,width,height,size_bytes) "
            "VALUES (?,91,'image/jpeg',1,1,70)",
            ("b" * 32 + ".jpg",),
        )
    command.downgrade(build_alembic_config(path), "0002")
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM sys_user").fetchone() == (2,)
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002",)
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name='sys_uploaded_image'"
            ).fetchall()
            == []
        )
    migrate_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM sys_user").fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM sys_uploaded_image").fetchone() == (0,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
