"""请求拥有独立 Session；提交由后续 service 工作单元显式决定。"""

from collections.abc import Iterator
from typing import cast

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    factory = cast(sessionmaker[Session], request.app.state.session_factory)
    with factory() as session:
        # close() 回滚未提交事务；此依赖不会替 repository 偷偷 commit。
        yield session


def get_write_session(request: Request) -> Iterator[Session]:
    """独立于默认鉴权依赖的 Session，首条 SQL 由 service 写事务决定。"""
    yield from get_session(request)
