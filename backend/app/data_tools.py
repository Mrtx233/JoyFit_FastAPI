"""本地显式数据工具；密码只从进程环境读取，默认旧导入为 dry-run。"""

import argparse
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import PROJECT_ROOT
from app.data_migration.sources import load_legacy_source
from app.data_migration.sql_parser import LegacySourceError
from app.data_migration.workflow import MigrationError, import_database, prepare_import
from app.data_setup import SeedError
from app.data_setup.catalog import init_catalog
from app.data_setup.demo import init_demo
from app.db.migrations import migrate_database


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def _report_path(value: str | None, mode: str) -> Path:
    path = (
        _path(value)
        if value
        else PROJECT_ROOT / "runtime" / "reports" / f"{mode}-{uuid4().hex}.json"
    )
    roots = (
        PROJECT_ROOT / "runtime",
        PROJECT_ROOT / "reports" / "private",
        PROJECT_ROOT / "backend" / "reports" / "private",
        PROJECT_ROOT / "docs" / "migration" / "private",
    )
    if not any(path.is_relative_to(root.resolve()) for root in roots):
        raise MigrationError("report_requires_private_directory")
    return path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="JoyFit 显式种子与隔离旧数据导入")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init-catalog", "init-demo"):
        seed = commands.add_parser(name)
        seed.add_argument("--database", required=True, help="明确的新项目数据库路径")
        seed.add_argument("--create", action="store_true", help="缺库时先正式迁移；不重建已有库")
    legacy = commands.add_parser("import-legacy")
    legacy.add_argument("--source-root", required=True)
    legacy.add_argument("--mode", required=True, choices=("base-full", "snapshot", "csv"))
    legacy.add_argument("--source-timezone", required=True, choices=("Asia/Shanghai", "UTC"))
    legacy.add_argument("--source-kind", choices=("real", "demo"), default="real")
    legacy.add_argument("--policy", choices=("strict", "sanitize-demo"), default="strict")
    legacy.add_argument("--mapping", help="仅本地的逐项映射 JSON，不入库")
    legacy.add_argument("--image-root", help="明确的旧 uploads/avatar 文件目录")
    legacy.add_argument("--report", help="只允许项目已忽略的私有报告目录；默认 runtime/reports")
    legacy.add_argument("--execute", action="store_true", help="显式写入全新隔离文件库")
    legacy.add_argument("--target", help="仅 execute 可用，必须位于 runtime/imports 下且不存在")
    legacy.add_argument("--allow-partial", action="store_true", help="确认 CSV 只是部分来源")
    return parser


def _legacy(args: argparse.Namespace) -> int:
    report_path = _report_path(args.report, args.mode)
    if report_path.exists():
        raise MigrationError("report_exists")
    if bool(args.target) != bool(args.execute) or (args.allow_partial and not args.execute):
        raise MigrationError("execute_requires_target_dry_run_has_no_target")
    target = _path(args.target) if args.target else None
    if target is not None and not target.is_relative_to(
        (PROJECT_ROOT / "runtime" / "imports").resolve()
    ):
        raise MigrationError("target_requires_runtime_imports_directory")
    if target is not None and target.exists():
        raise MigrationError("target_exists")
    source_root = _path(args.source_root)
    bundle = load_legacy_source(source_root, args.mode)
    plan = prepare_import(
        bundle,
        source_root,
        source_timezone=args.source_timezone,
        source_kind=args.source_kind,
        policy=args.policy,
        mapping_path=_path(args.mapping) if args.mapping else None,
        image_root=_path(args.image_root) if args.image_root else None,
    )
    result = plan.report
    if args.execute and result["valid"] and target is not None:
        result = import_database(plan, target, allow_partial=args.allow_partial)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as writer:
        writer.write(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    summary: dict[str, Any] = {
        "operation": result["operation"],
        "valid": result["valid"],
        "completeSnapshot": result["completeSnapshot"],
        "counts": result["counts"],
        "errors": len(result["errors"]),
        "warnings": len(result["warnings"]),
        "changes": len(result["changes"]),
        "sourceDigest": result["sourceDigest"],
        "report": str(report_path.relative_to(PROJECT_ROOT)),
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if result["valid"] else 2


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "import-legacy":
            return _legacy(args)
        password = os.environ.get("JOYFIT_DEMO_PASSWORD")
        if args.command == "init-demo" and password is None:
            raise SeedError("必须显式提供本地环境变量 JOYFIT_DEMO_PASSWORD")
        path = _path(args.database)
        if not path.is_relative_to((PROJECT_ROOT / "runtime").resolve()):
            raise SeedError("种子数据库必须位于项目 runtime 目录")
        if args.create and not path.exists():
            migrate_database(path)
        counts = (
            init_demo(path, password)
            if password is not None and args.command == "init-demo"
            else init_catalog(path)
        )
        print(
            json.dumps(
                {"operation": args.command, "counts": counts}, ensure_ascii=False, sort_keys=True
            )
        )
        return 0
    except (MigrationError, SeedError, LegacySourceError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    except (OSError, SQLAlchemyError, ValueError, RuntimeError):
        print(json.dumps({"error": "data_operation_failed_no_sensitive_details"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
