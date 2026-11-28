"""显式清理过期会话吊销摘要；应用启动不会执行该操作。"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from sqlalchemy import delete
from sqlalchemy.engine import CursorResult

from app.core.transactions import transaction
from app.db.engine import create_sqlite_engine
from app.db.session import create_session_factory
from app.models import TokenRevocation


def prune_expired_revocations(database_path: Path, *, now: datetime | None = None) -> int:
    """仅删除已过期摘要，并返回清理数量；不会打印或返回摘要值。"""
    path = database_path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("指定数据库文件不存在")
    current = now or datetime.now(UTC)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("清理时间必须显式使用时区")
    current = current.astimezone(UTC)

    engine = create_sqlite_engine(path)
    try:
        factory = create_session_factory(engine)
        with factory() as session, transaction(session, immediate=True):
            result = cast(
                CursorResult[Any],
                session.execute(
                    delete(TokenRevocation).where(TokenRevocation.expires_at <= current)
                ),
            )
            removed = result.rowcount
        return max(0, removed or 0)
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="显式清理已过期的Token吊销摘要。")
    parser.add_argument("--database", required=True, type=Path, help="现有SQLite数据库文件")
    arguments = parser.parse_args()
    try:
        removed = prune_expired_revocations(arguments.database)
    except (FileNotFoundError, ValueError, OSError) as error:
        parser.error(str(error))
    print(f"已清理过期会话摘要数量：{removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
