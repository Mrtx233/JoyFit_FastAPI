"""SQLite 在线迁移；连接与应用共用 FK/WAL/单一 BEGIN 策略。"""

from pathlib import Path
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy.engine import Connection

from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.models import Base
from app.models.base import DateOnly, ShanghaiDateTime, UTCDateTime

configuration = context.config
target_metadata = Base.metadata


def render_item(kind: str, value: object, autogen_context: AutogenContext) -> str | Literal[False]:
    # 版本保存独立 SQL 类型，不在重放时依赖可能继续演进的模型适配器。
    if kind == "type" and isinstance(value, UTCDateTime | ShanghaiDateTime):
        return "sa.DateTime()"
    if kind == "type" and isinstance(value, DateOnly):
        return "sa.Date()"
    return False


def run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
        transactional_ddl=True,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("本项目迁移须连接明确的 SQLite 文件；不支持未经连接验收的离线 DDL")
else:
    supplied_connection = configuration.attributes.get("connection")
    if supplied_connection is not None:
        run(supplied_connection)
    else:
        supplied_path = configuration.attributes.get("database_path")
        path = Path(supplied_path) if supplied_path is not None else Settings().database_path
        engine = create_sqlite_engine(path, allow_create=True)
        try:
            with engine.connect() as connection:
                run(connection)
        finally:
            engine.dispose()
