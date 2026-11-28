"""在独立文件库中验收正式迁移、连接配置及请求 Session。"""

import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import OperationalError

from app.db.engine import BUSY_TIMEOUT_MS, create_sqlite_engine
from app.db.migrations import build_alembic_config, migrate_database
from app.db.session import create_session_factory, get_session
from app.models import Base
from tests.conftest import TEST_KEY

BUSINESS_TABLES = {
    "sys_permission",
    "sys_role",
    "sys_role_permission",
    "sys_user",
    "sys_user_profile",
    "t_slogan_info",
    "t_activity_event",
    "t_store_province",
    "t_store",
    "y_user_store",
    "t_course_category",
    "t_course",
    "y_user_course_favorite",
    "t_store_course_schedule",
    "t_action_category",
    "t_action",
    "y_user_action_favorite",
    "t_forum_post",
    "t_forum_comment",
    "t_forum_like",
}
EXPECTED_TABLES = BUSINESS_TABLES | {"sys_token_revocation", "sys_data_batch", "sys_uploaded_image"}


@pytest.fixture
def migrated_database(tmp_path: Path) -> Path:
    path = tmp_path / "isolated" / "joyfit.db"
    migrate_database(path)
    return path


@pytest.fixture
def database_engine(migrated_database: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(migrated_database)
    try:
        yield engine
    finally:
        engine.dispose()


def test_empty_database_uses_formal_migration_without_create_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden_create_all(*args: object, **kwargs: object) -> None:
        raise AssertionError("正式迁移不能调用 metadata.create_all")

    monkeypatch.setattr(Base.metadata, "create_all", forbidden_create_all)
    path = tmp_path / "formal" / "joyfit.db"
    migrate_database(path)
    assert path.is_file()
    engine = create_sqlite_engine(path)
    try:
        with engine.connect() as connection:
            assert set(inspect(connection).get_table_names()) == EXPECTED_TABLES | {
                "alembic_version"
            }
            assert set(Base.metadata.tables) == EXPECTED_TABLES
            heads = ScriptDirectory.from_config(build_alembic_config(path)).get_heads()
            assert len(heads) == 1
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").all() == [
                (heads[0],)
            ]
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()


def test_repeated_upgrade_preserves_schema_and_existing_rows(migrated_database: Path) -> None:
    engine = create_sqlite_engine(migrated_database)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE test_migration_probe (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.exec_driver_sql(
                "INSERT INTO test_migration_probe (id, value) VALUES (?, ?)", (1, "合成保留标记")
            )
        with engine.connect() as connection:
            before = connection.exec_driver_sql(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            ).all()
    finally:
        engine.dispose()
    migrate_database(migrated_database)
    engine = create_sqlite_engine(migrated_database)
    try:
        with engine.connect() as connection:
            after = connection.exec_driver_sql(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            ).all()
            assert after == before
            assert connection.exec_driver_sql("SELECT value FROM test_migration_probe").all() == [
                ("合成保留标记",)
            ]
    finally:
        engine.dispose()


def test_isolated_downgrade_and_upgrade_round_trip(migrated_database: Path) -> None:
    command.downgrade(build_alembic_config(migrated_database), "base")
    with sqlite3.connect(migrated_database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert tables == {"alembic_version"}
        assert connection.execute("SELECT COUNT(*) FROM alembic_version").fetchone() == (0,)
    migrate_database(migrated_database)
    engine = create_sqlite_engine(migrated_database)
    try:
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES | {"alembic_version"}
    finally:
        engine.dispose()


@pytest.mark.parametrize("cyclic_comments", [False, True])
def test_populated_comment_graph_downgrade_is_atomic_and_rebuildable(
    migrated_database: Path, cyclic_comments: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_sqlite_engine(migrated_database)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO sys_role (id, role_code, role_name) VALUES (3, 'USER', '合成会员')"
            )
            connection.exec_driver_sql(
                "INSERT INTO sys_user (user_id, role_id, username, username_key, password) "
                "VALUES (1, 3, '合成评论用户', '合成评论用户', '合成不可登录占位散列')"
            )
            connection.exec_driver_sql(
                "INSERT INTO t_forum_post (post_id, user_id, title, content) "
                "VALUES (1, 1, '合成降级帖子', '合成降级内容')"
            )
            for comment_id in range(1, 6):
                connection.exec_driver_sql(
                    "INSERT INTO t_forum_comment "
                    "(comment_id, post_id, user_id, parent_id, content) VALUES (?, 1, 1, ?, ?)",
                    (
                        comment_id,
                        None if comment_id == 1 else comment_id - 1,
                        f"合成深层评论{comment_id}",
                    ),
                )
            if cyclic_comments:
                connection.exec_driver_sql(
                    "UPDATE t_forum_comment SET parent_id=5 WHERE comment_id=1"
                )
            assert (
                connection.exec_driver_sql("SELECT COUNT(*) FROM t_forum_comment").scalar_one() == 5
            )
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
            original_graph = connection.exec_driver_sql(
                "SELECT comment_id, parent_id FROM t_forum_comment ORDER BY comment_id"
            ).all()
        original_run = MigrationContext.run_migrations

        def fail_after_downgrade(context: MigrationContext, **kwargs: Any) -> None:
            original_run(context, **kwargs)
            raise RuntimeError("合成降级故障")

        with monkeypatch.context() as isolated_patch:
            isolated_patch.setattr(MigrationContext, "run_migrations", fail_after_downgrade)
            with pytest.raises(RuntimeError, match="合成降级故障"), engine.begin() as connection:
                interrupted_configuration = build_alembic_config(migrated_database)
                interrupted_configuration.attributes["connection"] = connection
                command.downgrade(interrupted_configuration, "base")
        with engine.connect() as connection:
            assert set(inspect(connection).get_table_names()) == EXPECTED_TABLES | {
                "alembic_version"
            }
            assert (
                connection.exec_driver_sql(
                    "SELECT comment_id, parent_id FROM t_forum_comment ORDER BY comment_id"
                ).all()
                == original_graph
            )
            heads = ScriptDirectory.from_config(build_alembic_config(migrated_database)).get_heads()
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").all() == [
                (heads[0],)
            ]
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        configuration = build_alembic_config(migrated_database)
        with engine.begin() as connection:
            configuration.attributes["connection"] = connection
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            command.downgrade(configuration, "base")
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert set(inspect(connection).get_table_names()) == {"alembic_version"}
            assert (
                connection.exec_driver_sql("SELECT COUNT(*) FROM alembic_version").scalar_one() == 0
            )
    finally:
        engine.dispose()
    migrate_database(migrated_database)
    engine = create_sqlite_engine(migrated_database)
    try:
        with engine.connect() as connection:
            assert set(inspect(connection).get_table_names()) == EXPECTED_TABLES | {
                "alembic_version"
            }
            for table in sorted(EXPECTED_TABLES):
                assert (
                    connection.exec_driver_sql(f'SELECT COUNT(*) FROM "{table}"').scalar_one() == 0
                )
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()


def test_alembic_cli_from_unrelated_chinese_working_directory(tmp_path: Path) -> None:
    backend_path = Path(__file__).resolve().parents[1]
    working_directory = tmp_path / "异地 工作目录"
    working_directory.mkdir()
    runtime_directory = tmp_path / "隔离 运行数据"
    environment = {
        key: value for key, value in os.environ.items() if not key.upper().startswith("JOYFIT_")
    }
    environment["JOYFIT_JWT_SECRET"] = TEST_KEY
    environment["JOYFIT_RUNTIME_DIR"] = str(runtime_directory)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(backend_path / "alembic.ini"),
            "upgrade",
            "head",
        ],
        cwd=working_directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, "隔离 Alembic CLI 执行失败"
    database_path = runtime_directory / "data" / "joyfit.db"
    assert database_path.is_file()
    assert list(working_directory.rglob("*.db")) == []
    engine = create_sqlite_engine(database_path)
    try:
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES | {"alembic_version"}
    finally:
        engine.dispose()


def test_default_engine_does_not_create_missing_database(tmp_path: Path) -> None:
    path = tmp_path / "missing.db"
    engine = create_sqlite_engine(path)
    try:
        with pytest.raises(OperationalError), engine.connect():
            pass
        assert not path.exists()
    finally:
        engine.dispose()


def test_failed_migration_rolls_back_ddl_and_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "interrupted" / "joyfit.db"
    original_run = MigrationContext.run_migrations

    def fail_after_statements(context: MigrationContext, **kwargs: Any) -> None:
        original_run(context, **kwargs)
        raise RuntimeError("合成迁移故障")

    with monkeypatch.context() as isolated_patch:
        isolated_patch.setattr(MigrationContext, "run_migrations", fail_after_statements)
        with pytest.raises(RuntimeError, match="合成迁移故障"):
            migrate_database(path)
    with sqlite3.connect(path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        assert tables == []
    migrate_database(path)
    engine = create_sqlite_engine(path)
    try:
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES | {"alembic_version"}
    finally:
        engine.dispose()


def test_connections_enforce_foreign_keys_timeout_and_persistent_wal(
    migrated_database: Path, database_engine: Engine
) -> None:
    with database_engine.connect() as first, database_engine.connect() as second:
        assert first.connection.driver_connection is not second.connection.driver_connection
        for connection in (first, second):
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == BUSY_TIMEOUT_MS
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "wal"
    another_engine = create_sqlite_engine(migrated_database)
    try:
        with another_engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 5000
    finally:
        another_engine.dispose()
    with sqlite3.connect(migrated_database) as raw_connection:
        assert raw_connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_default_engine_refuses_non_wal_database_without_repair(tmp_path: Path) -> None:
    path = tmp_path / "not-migrated.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE existing_data (id INTEGER PRIMARY KEY)")
    engine = create_sqlite_engine(path)
    try:
        with pytest.raises(RuntimeError, match="数据库日志模式未就绪"), engine.connect():
            pass
    finally:
        engine.dispose()
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_business_primary_keys_are_sqlite_integer_rowids(database_engine: Engine) -> None:
    with database_engine.connect() as connection:
        for name in sorted(BUSINESS_TABLES):
            columns = connection.exec_driver_sql(f'PRAGMA table_info("{name}")').all()
            primary_keys = [column for column in columns if column[5]]
            assert len(primary_keys) == 1, name
            assert primary_keys[0][2] == "INTEGER", name
        token_columns = connection.exec_driver_sql(
            'PRAGMA table_info("sys_token_revocation")'
        ).all()
        token_primary_key = [column for column in token_columns if column[5]]
        assert len(token_primary_key) == 1
        assert token_primary_key[0][1] == "token_hash"
        assert token_primary_key[0][2] in {"TEXT", "VARCHAR(64)"}


def test_session_factory_isolated_sessions_and_no_implicit_commit(database_engine: Engine) -> None:
    with database_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE test_session_probe (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
        )
    factory = create_session_factory(database_engine)
    with factory() as writer, factory() as reader:
        assert writer is not reader
        assert writer.identity_map is not reader.identity_map
        writer.execute(
            text("INSERT INTO test_session_probe (id, value) VALUES (:id, :value)"),
            {"id": 1, "value": "未提交合成值"},
        )
        assert reader.scalar(text("SELECT COUNT(*) FROM test_session_probe")) == 0
    with factory() as verifier:
        assert verifier.scalar(text("SELECT COUNT(*) FROM test_session_probe")) == 0
        verifier.execute(
            text("INSERT INTO test_session_probe (id, value) VALUES (:id, :value)"),
            {"id": 2, "value": "显式提交合成值"},
        )
        verifier.commit()
    with factory() as verifier:
        assert verifier.scalar(text("SELECT COUNT(*) FROM test_session_probe")) == 1


def test_request_dependency_rolls_back_on_request_close(database_engine: Engine) -> None:
    with database_engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE test_request_probe (id INTEGER PRIMARY KEY)")
    application = FastAPI()
    factory = create_session_factory(database_engine)
    application.state.session_factory = factory
    request = Request({"type": "http", "app": application})
    dependency = contextmanager(get_session)
    with dependency(request) as first_session, dependency(request) as second_session:
        assert first_session is not second_session
        first_session.execute(text("INSERT INTO test_request_probe (id) VALUES (1)"))
    with factory() as session:
        assert session.scalar(text("SELECT COUNT(*) FROM test_request_probe")) == 0
