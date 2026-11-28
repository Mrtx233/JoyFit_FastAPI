"""有序SELECT的SQL计数及分页；越界页不把超大OFFSET传给SQLite。"""

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session

from app.schemas.common import PageParams


def page_rows[*Ts](
    session: Session, statement: Select[*Ts], params: PageParams
) -> tuple[list[Row[*Ts]], int]:
    total = (
        session.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    )
    offset = (params.page - 1) * params.size
    if offset >= total:
        return [], total
    rows = session.execute(statement.limit(params.size).offset(offset)).all()
    return list(rows), total
