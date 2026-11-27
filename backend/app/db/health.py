"""只检查已有数据库和必要迁移，不在探针内创建/修复数据库。"""

from pathlib import Path

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.script.revision import RevisionError
from alembic.util.exc import CommandError
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import SQLAlchemyError

from app.db.engine import BUSY_TIMEOUT_MS
from app.db.migrations import build_alembic_config
from app.models import Base


def database_is_ready(engine: Engine, database_path: Path) -> bool:
    try:
        if not database_path.is_file():
            return False
        scripts = ScriptDirectory.from_config(build_alembic_config(database_path))
        expected = set(scripts.get_heads())
        if len(expected) != 1:
            return False
        with engine.connect() as connection:
            if set(MigrationContext.configure(connection).get_current_heads()) != expected:
                return False
            if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
                return False
            if connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() != BUSY_TIMEOUT_MS:
                return False
            if connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() != "wal":
                return False
            inspector = inspect(connection)
            if not set(Base.metadata.tables).issubset(inspector.get_table_names()):
                return False
            for name, table in Base.metadata.tables.items():
                columns = {column["name"] for column in inspector.get_columns(name)}
                if not set(table.columns.keys()).issubset(columns):
                    return False
            return connection.exec_driver_sql("PRAGMA foreign_key_check").first() is None
    except (SQLAlchemyError, OSError, RuntimeError, ValueError, CommandError, RevisionError):
        # HTTP 层只得到布尔值，不得到异常文本、URL、配置或私有磁盘路径。
        return False
