"""单一事务控制策略与每连接 SQLite 完整性配置。"""

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import Connection
from sqlalchemy.pool import ConnectionPoolEntry, QueuePool

BUSY_TIMEOUT_MS = 5000


def create_sqlite_engine(database_path: Path, *, allow_create: bool = False) -> Engine:
    """默认只打开已有文件；只有显式迁移允许建库、初始化 WAL。"""
    path = database_path.resolve()
    if allow_create:
        path.parent.mkdir(parents=True, exist_ok=True)
    uri = path.as_uri() + ("?mode=rwc" if allow_create else "?mode=rw")

    def connect() -> sqlite3.Connection:
        return sqlite3.connect(
            uri, uri=True, timeout=BUSY_TIMEOUT_MS / 1000, check_same_thread=False
        )

    engine = create_engine(
        "sqlite+pysqlite://", creator=connect, hide_parameters=True, poolclass=QueuePool
    )

    @event.listens_for(engine, "connect")
    def configure_connection(connection: sqlite3.Connection, record: ConnectionPoolEntry) -> None:
        # 关闭驱动的 legacy 自动 BEGIN；下面的 begin 事件是唯一事务控制源。
        connection.isolation_level = None
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            cursor.execute("PRAGMA journal_mode=WAL" if allow_create else "PRAGMA journal_mode")
            journal = cursor.fetchone()
            if journal is None or str(journal[0]).lower() != "wal":
                raise RuntimeError("数据库日志模式未就绪，请执行正式迁移")
            cursor.execute("PRAGMA foreign_keys")
            foreign_keys = cursor.fetchone()
            cursor.execute("PRAGMA busy_timeout")
            timeout = cursor.fetchone()
            if foreign_keys != (1,) or timeout != (BUSY_TIMEOUT_MS,):
                raise RuntimeError("数据库连接完整性配置失败")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def explicit_begin(connection: Connection) -> None:
        # 后续写工作单元在任何 SQL 之前明确选择 IMMEDIATE；不自动重试事务。
        mode = connection.get_execution_options().get("sqlite_begin_mode", "DEFERRED")
        if mode not in {"DEFERRED", "IMMEDIATE"}:
            raise ValueError("不支持的 SQLite 事务模式")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if mode == "IMMEDIATE" else "BEGIN")

    return engine
