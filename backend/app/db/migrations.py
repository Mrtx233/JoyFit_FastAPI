"""正式迁移入口；不依赖 cwd，不使用 create_all，也不导入业务种子。"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import PROJECT_ROOT


def build_alembic_config(database_path: Path) -> Config:
    configuration = Config(str(PROJECT_ROOT / "backend" / "alembic.ini"))
    configuration.attributes["database_path"] = database_path.resolve()
    return configuration


def migrate_database(database_path: Path, revision: str = "head") -> None:
    command.upgrade(build_alembic_config(database_path), revision)
