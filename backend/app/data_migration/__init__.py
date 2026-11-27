"""独立旧数据输入边界；导入不会执行旧 SQL 或创建业务数据。"""

from app.data_migration.sources import LEGACY_COLUMNS, SourceBundle, SourceFile, load_legacy_source
from app.data_migration.sql_parser import LegacySourceError, LegacyTables, LegacyValue

__all__ = [
    "LEGACY_COLUMNS",
    "LegacySourceError",
    "LegacyTables",
    "LegacyValue",
    "SourceBundle",
    "SourceFile",
    "load_legacy_source",
]
