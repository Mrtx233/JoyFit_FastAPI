"""Service 层事务工作单元；repository 不负责提交。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session


class TransactionStateError(RuntimeError):
    """拒绝复用已 autobegin 的 Session 启动新的外层业务事务。"""


@contextmanager
def transaction(session: Session, *, immediate: bool = False) -> Iterator[Session]:
    """提交或回滚一个工作单元，IMMEDIATE 必须在首次取连接时设置。"""
    if session.in_transaction():
        raise TransactionStateError(
            "业务工作单元必须使用未开始事务的 Session；"
            "鉴权查询后应更换 Session"
        )

    with session.begin():
        if immediate:
            # begin 事件在首次连接时读取 execution option，
            # 并在首条 SQL 前发出锁。
            session.connection(execution_options={"sqlite_begin_mode": "IMMEDIATE"})
        yield session
