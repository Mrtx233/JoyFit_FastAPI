"""严格预检与新文件库导入；从不连接旧 MySQL 或执行其 SQL。"""

import copy
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from sqlalchemy import Integer, UniqueConstraint, func, insert, select
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.data_migration.sources import LEGACY_COLUMNS, SourceBundle
from app.data_setup.catalog import PERMISSIONS
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.models import Base, DataBatch
from app.models.base import SHANGHAI, DateOnly, ShanghaiDateTime, UTCDateTime, scaled_integer

Rows = dict[str, list[dict[str, Any]]]
SCALED = {
    "height_cm": ("height_cm_x100", 100),
    "weight_kg": ("weight_kg_x100", 100),
    "center_lng": ("center_lng_x1e6", 1000000),
    "center_lat": ("center_lat_x1e6", 1000000),
    "store_lng": ("store_lng_x1e6", 1000000),
    "store_lat": ("store_lat_x1e6", 1000000),
}
IMPORT_ORDER = (
    "sys_role",
    "sys_permission",
    "sys_role_permission",
    "sys_user",
    "sys_user_profile",
    "t_store_province",
    "t_store",
    "y_user_store",
    "t_slogan_info",
    "t_activity_event",
    "t_course_category",
    "t_course",
    "t_action_category",
    "t_action",
    "y_user_course_favorite",
    "y_user_action_favorite",
    "t_forum_post",
    "t_forum_comment",
    "t_forum_like",
    "t_store_course_schedule",
)
BCRYPT = re.compile(r"\$2[aby]\$(?:0[4-9]|[12][0-9]|3[01])\$[./A-Za-z0-9]{53}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DATETIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?")


class MigrationError(ValueError):
    """仅固定错误码可以到终端，不带底层数据或异常参数。"""


@dataclass
class ImportPlan:
    rows: Rows = field(repr=False)
    report: dict[str, Any]
    assets: dict[str, Path] = field(default_factory=dict, repr=False)
    asset_digests: dict[str, str] = field(default_factory=dict, repr=False)
    validation_digest: str = field(default="", repr=False)


def _issue(
    report: dict[str, Any],
    bucket: str,
    code: str,
    table: str = "",
    pk: object = None,
    column: str = "",
) -> None:
    # PK只允许数字；不把用户名、手机号、路径、散列或Token放入报告。
    report[bucket].append(
        {
            "code": code,
            "table": table,
            "id": pk if type(pk) is int else None,
            "field": column,
        }
    )


def _pk(table: str) -> str:
    return str(next(iter(Base.metadata.tables[table].primary_key.columns)).name)


def _mapping(rows: Rows, path: Path | None, report: dict[str, Any]) -> None:
    if path is None:
        report["mappingDigest"] = None
        return
    try:
        raw = path.read_bytes()
        data = json.loads(raw)
        if set(data) != {"version", "changes"} or data["version"] != 1:
            raise ValueError
        if not isinstance(data["changes"], list):
            raise ValueError
        seen = set()
        for change in data["changes"]:
            if set(change) != {"table", "pk", "field", "value"}:
                raise ValueError
            table, key, column = change["table"], change["pk"], change["field"]
            if table not in IMPORT_ORDER or type(key) is not int:
                raise ValueError
            if column not in LEGACY_COLUMNS[table] or column in {_pk(table), "password"}:
                raise ValueError
            identity = (table, key, column)
            if identity in seen or not isinstance(change["value"], str | int | type(None)):
                raise ValueError
            matches = [row for row in rows[table] if str(row.get(_pk(table))) == str(key)]
            if len(matches) != 1:
                raise ValueError
            matches[0][column] = change["value"]
            seen.add(identity)
            _issue(report, "changes", "explicit_mapping", table, key, column)
        report["mappingDigest"] = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, TypeError, KeyError):
        raise MigrationError("mapping_invalid") from None


def _convert(value: Any, column: Any, timezone_name: str) -> Any:
    if value is None:
        return None
    if isinstance(column.type, Integer):
        number = Decimal(str(value))
        if (
            not number.is_finite()
            or number < -(2**63)
            or number >= 2**63
            or number != number.to_integral_value()
        ):
            raise ValueError
        result = int(number)
        if not -(2**63) <= result < 2**63:
            raise ValueError
        return result
    if isinstance(column.type, DateOnly):
        if not isinstance(value, str) or not DATE.fullmatch(value):
            raise ValueError
        return date.fromisoformat(value)
    if isinstance(column.type, UTCDateTime | ShanghaiDateTime):
        if not isinstance(value, str) or not DATETIME.fullmatch(value):
            raise ValueError
        source_zone = SHANGHAI if timezone_name == "Asia/Shanghai" else UTC
        parsed = datetime.fromisoformat(value).replace(tzinfo=source_zone)
        return parsed.astimezone(SHANGHAI if isinstance(column.type, ShanghaiDateTime) else UTC)
    if isinstance(value, int | Decimal) and not isinstance(value, bool):
        return str(value)
    if not isinstance(value, str):
        raise ValueError
    return value


def _unique_and_relations(rows: Rows, report: dict[str, Any]) -> None:
    for name in IMPORT_ORDER:
        table = Base.metadata.tables[name]
        keys = [[_pk(name)]] + [
            [str(column.name) for column in constraint.columns]
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        ]
        for columns in keys:
            grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
            for row in rows[name]:
                values = tuple(row.get(column) for column in columns)
                if None not in values:
                    grouped[values].append(row)
            for group in grouped.values():
                if len(group) > 1:
                    for row in group:
                        _issue(
                            report,
                            "errors",
                            "duplicate_key",
                            name,
                            row.get(_pk(name)),
                            ",".join(columns),
                        )
        for constraint in table.foreign_key_constraints:
            elements = list(constraint.elements)
            parent = elements[0].column.table.name
            parent_keys = {
                tuple(row.get(element.column.name) for element in elements) for row in rows[parent]
            }
            for row in rows[name]:
                values = tuple(row.get(element.parent.name) for element in elements)
                if None not in values and values not in parent_keys:
                    _issue(
                        report,
                        "errors",
                        "orphan_reference",
                        name,
                        row.get(_pk(name)),
                        ",".join(element.parent.name for element in elements),
                    )


def _business_checks(rows: Rows, report: dict[str, Any]) -> None:
    allowed_permissions = {code for code, _ in PERMISSIONS}
    imported_permissions = {row.get("permission_code") for row in rows["sys_permission"]}
    for row in rows["sys_permission"]:
        if row.get("permission_code") not in allowed_permissions:
            _issue(
                report,
                "errors",
                "unknown_permission_code",
                "sys_permission",
                row.get("id"),
                "permission_code",
            )
    if allowed_permissions - imported_permissions:
        _issue(
            report,
            "warnings",
            "source_grants_preserved_new_permissions_not_added",
            "sys_permission",
            column="permission_code",
        )
    comments = {row.get("comment_id"): row for row in rows["t_forum_comment"]}
    for key, row in comments.items():
        seen = {key}
        parent = row.get("parent_id")
        while parent is not None and parent in comments:
            if parent in seen:
                _issue(report, "errors", "comment_cycle", "t_forum_comment", key, "parent_id")
                break
            seen.add(parent)
            parent = comments[parent].get("parent_id")
    likes = Counter(row.get("post_id") for row in rows["t_forum_like"])
    active_comments = Counter(
        row.get("post_id") for row in rows["t_forum_comment"] if row.get("status") == 1
    )
    for row in rows["t_forum_post"]:
        for column, expected in (("like_count", likes), ("comment_count", active_comments)):
            if row.get(column) != expected[row.get("post_id")]:
                _issue(
                    report,
                    "errors",
                    "forum_counter_mismatch",
                    "t_forum_post",
                    row.get("post_id"),
                    column,
                )
    provinces = {
        row.get("province_id"): row.get("province_name") for row in rows["t_store_province"]
    }
    for row in rows["t_store"]:
        if row.get("province_name") not in (None, provinces.get(row.get("province_id"))):
            _issue(
                report,
                "errors",
                "province_name_mismatch",
                "t_store",
                row.get("store_id"),
                "province_name",
            )
    users = {row.get("user_id"): row for row in rows["sys_user"]}
    latest: dict[int, dict[str, Any]] = {}
    for row in sorted(rows["y_user_store"], key=lambda row: row.get("id") or 0):
        if type(row.get("user_id")) is int:
            latest[row["user_id"]] = row
    schedules = [row for row in rows["t_store_course_schedule"] if row.get("status") == 1]
    for index, row in enumerate(schedules):
        coach_id = row.get("coach_id")
        if coach_id is not None:
            coach = users.get(coach_id, {})
            if (
                coach.get("role_id") != 4
                or coach.get("status") != 1
                or latest.get(coach_id, {}).get("store_id") != row.get("store_id")
            ):
                _issue(
                    report,
                    "errors",
                    "coach_not_current_store",
                    "t_store_course_schedule",
                    row.get("schedule_id"),
                    "coach_id",
                )
        if not isinstance(row.get("start_time"), datetime) or not isinstance(
            row.get("end_time"), datetime
        ):
            continue
        for other in schedules[:index]:
            if not isinstance(other.get("start_time"), datetime) or not isinstance(
                other.get("end_time"), datetime
            ):
                continue
            same_room = (
                row.get("classroom_name") is not None
                and row.get("classroom_name") == other.get("classroom_name")
                and row.get("store_id") == other.get("store_id")
            )
            same_coach = coach_id is not None and coach_id == other.get("coach_id")
            same_course = (row.get("store_id"), row.get("course_id")) == (
                other.get("store_id"),
                other.get("course_id"),
            )
            if (
                (same_room or same_coach or same_course)
                and row["start_time"] < other["end_time"]
                and other["start_time"] < row["end_time"]
            ):
                _issue(
                    report,
                    "errors",
                    "schedule_overlap",
                    "t_store_course_schedule",
                    row.get("schedule_id"),
                    "start_time",
                )


def _images(
    rows: Rows,
    root: Path | None,
    report: dict[str, Any],
) -> tuple[dict[str, Path], dict[str, str]]:
    assets: dict[str, Path] = {}
    digests: dict[str, str] = {}
    for table, records in rows.items():
        for row in records:
            for column, value in list(row.items()):
                if not (column.endswith("_url") or column == "category_url") or not value:
                    continue
                try:
                    parsed = urlsplit(value)
                    if parsed.scheme and parsed.scheme not in {"http", "https"}:
                        raise ValueError
                    if parsed.netloc and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
                        _issue(
                            report,
                            "warnings",
                            "external_image_not_downloaded",
                            table,
                            row.get(_pk(table)),
                            column,
                        )
                        continue
                    path = unquote(parsed.path)
                    prefix = next(
                        (
                            prefix
                            for prefix in ("/uploads/avatar/", "/avatar/")
                            if path.startswith(prefix)
                        ),
                        None,
                    )
                    if prefix is None or parsed.query or parsed.fragment:
                        _issue(
                            report,
                            "errors",
                            "image_mapping_required",
                            table,
                            row.get(_pk(table)),
                            column,
                        )
                        continue
                    relative = path[len(prefix) :]
                    if (
                        not relative
                        or chr(92) in relative
                        or any(part in {"", ".", ".."} for part in relative.split("/"))
                        or ":" in relative
                        or chr(0) in relative
                    ):
                        raise ValueError
                    row[column] = f"/uploads/avatar/{relative}"
                    if value != row[column]:
                        _issue(
                            report,
                            "changes",
                            "legacy_image_relative_path",
                            table,
                            row.get(_pk(table)),
                            column,
                        )
                    source = (root / relative).resolve() if root is not None else None
                    if source is not None and root is not None and not source.is_relative_to(root):
                        _issue(
                            report,
                            "errors",
                            "image_path_boundary",
                            table,
                            row.get(_pk(table)),
                            column,
                        )
                        continue
                    if source is None or not source.is_file():
                        _issue(
                            report, "warnings", "image_missing", table, row.get(_pk(table)), column
                        )
                        continue
                    assets[relative] = source
                    digests[relative] = hashlib.sha256(source.read_bytes()).hexdigest()
                except (ValueError, OSError, TypeError):
                    _issue(
                        report, "errors", "image_path_invalid", table, row.get(_pk(table)), column
                    )
    return assets, digests


def _fingerprint(plan: ImportPlan) -> str:
    # 仅用于内存防误改及完整性比较；不输出含个人资料的序列化正文。
    value = json.dumps(
        {
            "rows": plan.rows,
            "assets": plan.asset_digests,
            "report": plan.report,
            "assetSources": {key: str(value) for key, value in plan.assets.items()},
        },
        sort_keys=True,
        default=str,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _insert_rows(connection: Connection, rows: Rows, report: dict[str, Any] | None) -> None:
    # 延迟检查不等于关闭外键；同帖深层父评论可能在文件后面。
    connection.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
    for name in IMPORT_ORDER:
        table = Base.metadata.tables[name]
        statement = table.insert()
        for row in rows[name]:
            if report is None:
                connection.execute(statement, row)
            else:
                try:
                    with connection.begin_nested():
                        connection.execute(statement, row)
                except (SQLAlchemyError, ValueError, OverflowError) as error:
                    constraint_name = ""
                    column_name = ""
                    if isinstance(error, IntegrityError):
                        for constraint in table.constraints:
                            if str(error.orig) == f"CHECK constraint failed: {constraint.name}":
                                constraint_name = str(constraint.name)
                                column_name = next(
                                    (
                                        column.name
                                        for column in table.c
                                        if constraint_name.startswith(f"ck_{name}_{column.name}_")
                                    ),
                                    "",
                                )
                                break
                    _issue(
                        report, "errors", "schema_constraint", name, row.get(_pk(name)), column_name
                    )
                    if constraint_name:
                        report["errors"][-1]["constraint"] = constraint_name
    for name, rowid, _parent, _fkid in connection.exec_driver_sql("PRAGMA foreign_key_check"):
        if report is None:
            raise MigrationError("foreign_key_check_failed")
        _issue(report, "errors", "database_foreign_key", name, rowid)


def prepare_import(
    bundle: SourceBundle,
    source_root: Path,
    *,
    source_timezone: str,
    policy: str = "strict",
    source_kind: str = "real",
    mapping_path: Path | None = None,
    image_root: Path | None = None,
) -> ImportPlan:
    if source_timezone not in {"Asia/Shanghai", "UTC"}:
        raise MigrationError("source_timezone_required")
    if policy not in {"strict", "sanitize-demo"} or source_kind not in {"real", "demo"}:
        raise MigrationError("policy_invalid")
    if policy == "sanitize-demo" and source_kind != "demo":
        raise MigrationError("sanitize_requires_demo_source")
    report: dict[str, Any] = {
        "version": 1,
        "operation": "dry-run",
        "mode": bundle.mode,
        "sourceTimezone": source_timezone,
        "policy": policy,
        "sourceKind": source_kind,
        "completeSnapshot": bundle.mode != "csv",
        "counts": {table: len(bundle.tables.get(table, [])) for table in LEGACY_COLUMNS},
        "sourceFiles": [
            {"path": item.relative_path, "sha256": item.sha256} for item in bundle.files
        ],
        "errors": [],
        "warnings": [],
        "changes": [],
    }
    report["sourceDigest"] = hashlib.sha256(
        json.dumps(
            report["sourceFiles"],
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    if bundle.mode == "csv":
        _issue(report, "warnings", "csv_partial_source")
    if report["counts"]["sys_token_revocation"]:
        _issue(report, "warnings", "old_sessions_excluded", "sys_token_revocation")
    raw_rows: Rows = copy.deepcopy(bundle.tables)
    for name in IMPORT_ORDER:
        raw_rows.setdefault(name, [])
    _mapping(raw_rows, mapping_path, report)
    rows: Rows = {name: [] for name in IMPORT_ORDER}
    for name in IMPORT_ORDER:
        table = Base.metadata.tables[name]
        for raw in raw_rows[name]:
            converted: dict[str, Any] = {}
            for missing in set(LEGACY_COLUMNS[name]) - set(raw):
                _issue(
                    report,
                    "errors",
                    "missing_source_column",
                    name,
                    _numeric_pk(raw.get(_pk(name))),
                    missing,
                )
            for old_name, value in raw.items():
                new_name, scale = SCALED.get(old_name, (old_name, 1))
                column = table.c[new_name]
                try:
                    if bundle.mode == "csv" and value == "" and column.nullable:
                        value = None
                        _issue(
                            report,
                            "changes",
                            "csv_empty_nullable_to_null",
                            name,
                            _numeric_pk(raw.get(_pk(name))),
                            old_name,
                        )
                    if name == "sys_user" and old_name == "phone" and isinstance(value, str):
                        normalized = value.strip() or None
                        if normalized != value:
                            _issue(
                                report,
                                "changes",
                                "phone_whitespace_normalized",
                                name,
                                _numeric_pk(raw.get("user_id")),
                                old_name,
                            )
                        value = normalized
                    if scale != 1:
                        converted[new_name] = scaled_integer(
                            None if value is None else Decimal(str(value)),
                            scale,
                        )
                    else:
                        converted[new_name] = _convert(value, column, source_timezone)
                except (ValueError, InvalidOperation, OverflowError, TypeError):
                    _issue(
                        report,
                        "errors",
                        "invalid_value",
                        name,
                        _numeric_pk(raw.get(_pk(name))),
                        old_name,
                    )
                    converted[new_name] = None
            if name == "sys_user":
                username = converted.get("username")
                converted["username_key"] = (
                    username.strip().casefold() if isinstance(username, str) else None
                )
                converted["auth_version"] = 1
                if not isinstance(username, str) or username != username.strip():
                    _issue(
                        report,
                        "errors",
                        "username_not_trimmed",
                        name,
                        converted.get("user_id"),
                        "username",
                    )
                if not isinstance(converted.get("password"), str) or not BCRYPT.fullmatch(
                    converted["password"]
                ):
                    _issue(
                        report,
                        "errors",
                        "bcrypt_hash_invalid",
                        name,
                        converted.get("user_id"),
                        "password",
                    )
            rows[name].append(converted)
    if policy == "sanitize-demo":
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows["sys_user"]:
            if row.get("phone") is not None:
                groups[row["phone"]].append(row)
        for group in groups.values():
            if len(group) > 1:
                for row in group:
                    row["phone"] = None
                    _issue(
                        report,
                        "changes",
                        "duplicate_phone_group_to_null",
                        "sys_user",
                        row.get("user_id"),
                        "phone",
                    )
    courses = {row.get("course_id"): row for row in rows["t_course"]}
    for row in rows["t_store_course_schedule"]:
        duration = courses.get(row.get("course_id"), {}).get("duration_minutes")
        row["duration_minutes"] = duration if duration is not None else 120
        _issue(
            report,
            "changes",
            "duration_from_current_course" if duration is not None else "duration_fallback_120",
            "t_store_course_schedule",
            row.get("schedule_id"),
            "duration_minutes",
        )
        try:
            row["end_time"] = row["start_time"] + timedelta(minutes=row["duration_minutes"])
        except (ValueError, OverflowError, TypeError):
            row["end_time"] = None
            _issue(
                report,
                "errors",
                "schedule_end_invalid",
                "t_store_course_schedule",
                row.get("schedule_id"),
                "end_time",
            )
    _unique_and_relations(rows, report)
    _business_checks(rows, report)
    if not source_root.resolve().is_dir():
        raise MigrationError("source_root_missing")
    assets, digests = _images(
        rows, image_root.resolve() if image_root is not None else None, report
    )
    with tempfile.TemporaryDirectory(prefix="joyfit-preflight-") as directory:
        path = Path(directory) / "validation.db"
        migrate_database(path)
        engine = create_sqlite_engine(path)
        try:
            with engine.connect() as connection:
                transaction = connection.begin()
                try:
                    _insert_rows(connection, rows, report)
                finally:
                    transaction.rollback()
        finally:
            engine.dispose()
    report["valid"] = not report["errors"]
    report["importCounts"] = {name: len(records) for name, records in rows.items()}
    report["imagesToCopy"] = len(assets)
    plan = ImportPlan(rows, report, assets, digests)
    plan.validation_digest = _fingerprint(plan)
    return plan


def _numeric_pk(value: Any) -> int | None:
    try:
        result = int(str(value))
        return result if str(result) == str(value) else None
    except (ValueError, TypeError):
        return None


def import_database(
    plan: ImportPlan, target: Path, *, allow_partial: bool = False
) -> dict[str, Any]:
    if not plan.report.get("valid") or plan.report["errors"]:
        raise MigrationError("preflight_failed")
    if not plan.validation_digest or _fingerprint(plan) != plan.validation_digest:
        raise MigrationError("plan_changed_after_validation")
    if not plan.report["completeSnapshot"] and not allow_partial:
        raise MigrationError("partial_source_requires_acknowledgement")
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    assets_target = target.with_name(target.name + ".assets")
    if assets_target.exists():
        raise MigrationError("asset_target_exists")
    try:
        with target.open("xb"):
            pass
    except FileExistsError:
        raise MigrationError("target_exists") from None
    # 独占预约目标后才创建；失败保留失败库供检查，从不覆盖/删除用户文件。
    result = copy.deepcopy(plan.report)
    result["operation"] = "imported-isolated"
    result["selectedForRuntime"] = False
    try:
        migrate_database(target)
        if plan.assets:
            assets_target.mkdir()
        for relative, source in plan.assets.items():
            if source.resolve(strict=True) != source:
                raise MigrationError("image_path_changed_after_validation")
            content = source.read_bytes()
            if source.resolve(strict=True) != source:
                raise MigrationError("image_path_changed_after_validation")
            if hashlib.sha256(content).hexdigest() != plan.asset_digests[relative]:
                raise MigrationError("image_changed_after_validation")
            destination = assets_target / "uploads" / "avatar" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as writer:
                writer.write(content)
        engine = create_sqlite_engine(target)
        try:
            with engine.connect() as connection:
                connection.execution_options(sqlite_begin_mode="IMMEDIATE")
                with connection.begin():
                    _insert_rows(connection, plan.rows, None)
                    for name in IMPORT_ORDER:
                        count = connection.scalar(
                            select(func.count()).select_from(Base.metadata.tables[name])
                        )
                        if count != len(plan.rows[name]):
                            raise MigrationError("import_count_mismatch")
                    connection.execute(
                        insert(DataBatch).values(
                            kind="legacy-import",
                            batch_key="legacy:" + plan.report["sourceDigest"],
                            mode=plan.report["mode"],
                            source_digest=plan.report["sourceDigest"],
                            manifest_json=json.dumps(result, ensure_ascii=False, sort_keys=True),
                        )
                    )
            with engine.connect() as connection:
                if connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok":
                    raise MigrationError("integrity_check_failed")
                if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                    raise MigrationError("foreign_key_check_failed")
        finally:
            engine.dispose()
        return result
    except (OSError, SQLAlchemyError, ValueError):
        raise MigrationError("isolated_import_failed_target_preserved") from None
