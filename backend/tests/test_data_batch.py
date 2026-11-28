"""0002基础设施迁移的严格CHECK及既有业务数据保留。"""

import sqlite3
from pathlib import Path

import pytest

from app.db.migrations import migrate_database

INSERT = (
    "INSERT INTO sys_data_batch (kind,batch_key,source_digest,manifest_json,created_at) "
    "VALUES (?,?,?,?,?)"
)


@pytest.mark.parametrize(
    "digest",
    [1, b"a" * 64, "a" * 64 + chr(0) + "ignored", "g" * 64, "a" * 63],
    ids=["numeric", "blob", "nul-suffix", "non-hex", "short"],
)
def test_batch_digest_check_uses_real_sqlite(tmp_path: Path, digest: object) -> None:
    path = tmp_path / "batch.db"
    migrate_database(path)
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                INSERT,
                ("catalog", "invalid", digest, "{}", "2026-11-27 12:00:00.000000"),
            )
        assert connection.execute("SELECT count(*) FROM sys_data_batch").fetchone() == (0,)


@pytest.mark.parametrize(
    "created_at",
    [
        "2026-02-30 12:00:00.000000",
        "2026-11-27 24:00:00.000000",
        "2026-11-27 12:00:00.00000X",
        "2026-11-27 12:00:00,000000",
        "2026-11-27 12:00:00.00000",
    ],
)
def test_batch_timestamp_check_uses_real_sqlite(tmp_path: Path, created_at: str) -> None:
    path = tmp_path / "batch.db"
    migrate_database(path)
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(INSERT, ("catalog", "invalid", "a" * 64, "{}", created_at))
        assert connection.execute("SELECT count(*) FROM sys_data_batch").fetchone() == (0,)


def test_batch_accepts_last_microsecond(tmp_path: Path) -> None:
    path = tmp_path / "batch.db"
    migrate_database(path)
    value = "2026-11-27 23:59:59.999999"
    with sqlite3.connect(path) as connection:
        connection.execute(INSERT, ("catalog", "boundary", "a" * 64, "{}", value))
        assert connection.execute("SELECT created_at FROM sys_data_batch").fetchall() == [(value,)]


def test_upgrade_from_0001_preserves_business_rows(tmp_path: Path) -> None:
    path = tmp_path / "existing.db"
    migrate_database(path, "0001")
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("INSERT INTO sys_role VALUES (3,'USER','合成原角色')")
        connection.execute(
            "INSERT INTO sys_user (user_id,role_id,username,username_key,password) "
            "VALUES (91,3,'合成保留账号','合成保留账号','合成不可登录旧散列')"
        )
        before = connection.execute("SELECT * FROM sys_user").fetchall()
    migrate_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT * FROM sys_user").fetchall() == before
        assert connection.execute("SELECT * FROM sys_role").fetchall() == [
            (3, "USER", "合成原角色")
        ]
        assert connection.execute("SELECT * FROM sys_data_batch").fetchall() == []
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0003",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
