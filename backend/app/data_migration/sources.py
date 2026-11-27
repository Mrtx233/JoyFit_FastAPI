"""互斥、显式的旧数据来源；固定 CSV 列序来自已复核旧 DDL。"""

import csv
import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Literal, cast

from app.data_migration.sql_parser import LegacySourceError, LegacyTables, parse_sql_inserts

LegacyMode = Literal["base-full", "snapshot", "csv"]
LEGACY_COLUMNS = MappingProxyType(
    {
        "sys_permission": ("id", "permission_code", "permission_name", "menu_path"),
        "sys_role": ("id", "role_code", "role_name"),
        "sys_role_permission": ("id", "role_id", "permission_id"),
        "sys_user": ("user_id", "role_id", "username", "password", "real_name", "phone", "status"),
        "sys_user_profile": (
            "profile_id",
            "user_id",
            "level",
            "gender",
            "birthday",
            "height_cm",
            "weight_kg",
            "avatar_url",
            "intro",
            "create_time",
            "join_time",
            "expire_date",
        ),
        "t_slogan_info": (
            "slogan_id",
            "slogan_name",
            "slogan_content",
            "slogan_image_url",
            "status",
        ),
        "t_activity_event": (
            "event_id",
            "title",
            "event_date",
            "location",
            "status",
            "description",
            "tags",
            "prize",
            "scale",
            "created_at",
            "updated_at",
        ),
        "t_store_province": ("province_id", "province_name", "center_lng", "center_lat"),
        "t_store": (
            "store_id",
            "store_name",
            "store_type",
            "province_id",
            "province_name",
            "city",
            "district",
            "address",
            "store_phone",
            "store_image_url",
            "store_introduction",
            "business_hours",
            "is_operating",
            "store_lng",
            "store_lat",
        ),
        "y_user_store": ("id", "user_id", "role_id", "store_id", "created_at"),
        "t_course_category": (
            "category_id",
            "category_name",
            "category_url",
            "description",
            "status",
        ),
        "t_course": (
            "course_id",
            "course_name",
            "category_id",
            "course_difficulty",
            "duration_minutes",
            "max_participants",
            "schedule_info",
            "description",
            "status",
        ),
        "y_user_course_favorite": ("favorite_id", "user_id", "course_id", "created_at"),
        "t_store_course_schedule": (
            "schedule_id",
            "store_id",
            "course_id",
            "coach_id",
            "course_date",
            "start_time",
            "classroom_name",
            "status",
            "created_at",
            "updated_at",
        ),
        "t_action_category": ("category_id", "category_name", "category_image_url"),
        "t_action": (
            "action_id",
            "action_name",
            "category_id",
            "action_difficulty",
            "action_image_url",
            "action_steps",
            "attention_points",
            "applicable_equipment",
            "applicable_store_type",
        ),
        "y_user_action_favorite": ("favorite_id", "user_id", "action_id", "created_at"),
        "t_forum_post": (
            "post_id",
            "user_id",
            "title",
            "content",
            "like_count",
            "comment_count",
            "created_at",
            "status",
        ),
        "t_forum_comment": (
            "comment_id",
            "post_id",
            "user_id",
            "parent_id",
            "content",
            "created_at",
            "status",
        ),
        "t_forum_like": ("like_id", "post_id", "user_id", "created_at"),
        "sys_token_revocation": ("token_hash", "expires_at"),
    }
)
SQL_FILES = MappingProxyType(
    {
        "base-full": (
            "JoyFit_Sql/seed_base.sql",
            "JoyFit_Sql/seed_store_members.sql",
            "JoyFit_Sql/seed_store_coaches.sql",
        ),
        "snapshot": ("JoyFit_Sql/seed_snapshot.sql",),
    }
)
CSV_FILES = tuple(
    f"JoyFit_Sql_Csv/{table}.csv" for table in LEGACY_COLUMNS if table != "sys_token_revocation"
)


@dataclass(frozen=True, slots=True)
class SourceFile:
    relative_path: str
    sha256: str


@dataclass(frozen=True, slots=True)
class SourceBundle:
    mode: LegacyMode
    tables: LegacyTables = field(repr=False)
    files: tuple[SourceFile, ...]


def _read_file(root: Path, relative_path: str) -> bytes:
    try:
        path = (root / relative_path).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise LegacySourceError("source_path_boundary", relative_path)
        return path.read_bytes()
    except LegacySourceError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise LegacySourceError("source_file_unavailable", relative_path) from None


def load_legacy_source(source_root: Path, mode: str) -> SourceBundle:
    """完整加载所选输入后返回；不混用模式、不推测缺失文件、不连接数据库。

    CSV 严格保留空字符串和文本 NULL；旧导出没有无歧义的 NULL 标记，
    字段级空值含义由后续预检处理。空文件表示该表零条记录。
    """
    if mode not in {"base-full", "snapshot", "csv"}:
        raise LegacySourceError("invalid_source_mode", "source")
    try:
        root = source_root.resolve(strict=True)
        if not root.is_dir():
            raise LegacySourceError("source_root_unavailable", "source")
    except (OSError, RuntimeError, ValueError):
        raise LegacySourceError("source_root_unavailable", "source") from None
    tables: LegacyTables = {table: [] for table in LEGACY_COLUMNS}
    files: list[SourceFile] = []
    relative_paths = CSV_FILES if mode == "csv" else SQL_FILES[mode]
    for relative_path in relative_paths:
        content = _read_file(root, relative_path)
        files.append(SourceFile(relative_path, hashlib.sha256(content).hexdigest()))
        if mode == "csv":
            table = Path(relative_path).stem
            columns = LEGACY_COLUMNS[table]
            try:
                with io.StringIO(content.decode("utf-8-sig"), newline="") as source:
                    reader = csv.reader(source, strict=True)
                    for row in reader:
                        if len(row) != len(columns):
                            raise LegacySourceError(
                                "csv_column_count_mismatch",
                                relative_path,
                                line_number=reader.line_num,
                            )
                        tables[table].append(dict(zip(columns, row, strict=True)))
            except (UnicodeError, csv.Error, OSError):
                raise LegacySourceError("invalid_csv", relative_path) from None
        else:
            try:
                sql = content.decode("utf-8-sig")
            except UnicodeError:
                raise LegacySourceError("invalid_sql_encoding", relative_path) from None
            parsed = parse_sql_inserts(sql, table_columns=LEGACY_COLUMNS, source_name=relative_path)
            if not parsed:
                raise LegacySourceError("sql_without_insert_data", relative_path)
            for table, records in parsed.items():
                tables[table].extend(records)
    return SourceBundle(cast(LegacyMode, mode), tables, tuple(files))
