from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.core.transactions import TransactionStateError, transaction
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database


@pytest.fixture
def migrated_database(tmp_path: Path) -> Iterator[tuple[Engine, Path]]:
    database_path = tmp_path / "transaction-step05.db"
    migrate_database(database_path)
    engine = create_sqlite_engine(database_path)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE step05_probe (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
        )
    yield engine, database_path
    engine.dispose()


def test_transaction_commits_and_rolls_back_the_whole_unit(
    migrated_database: tuple[Engine, Path],
) -> None:
    engine, _ = migrated_database
    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        with transaction(session):
            session.execute(text("INSERT INTO step05_probe(value) VALUES ('committed')"))

    with Session(engine) as session:
        assert session.scalar(text("SELECT count(*) FROM step05_probe")) == 1

    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        with pytest.raises(RuntimeError, match="injected failure"):
            with transaction(session):
                session.execute(text("INSERT INTO step05_probe(value) VALUES ('rolled back')"))
                raise RuntimeError("injected failure")

    with Session(engine) as session:
        assert session.scalars(text("SELECT value FROM step05_probe ORDER BY id")).all() == [
            "committed"
        ]


def test_immediate_mode_is_selected_before_the_first_business_sql(
    migrated_database: tuple[Engine, Path],
) -> None:
    engine, _ = migrated_database
    events: list[tuple[str, str]] = []

    @event.listens_for(engine, "begin")
    def record_begin(connection: Connection) -> None:
        events.append(("begin", str(connection.get_execution_options().get("sqlite_begin_mode"))))

    @event.listens_for(engine, "before_cursor_execute")
    def record_sql(
        connection: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        events.append(("sql", statement))

    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        with transaction(session, immediate=True):
            session.execute(text("INSERT INTO step05_probe(value) VALUES ('immediate')"))

    assert events[0] == ("sql", "BEGIN IMMEDIATE")
    assert events[1] == ("begin", "IMMEDIATE")
    assert events[2][0] == "sql" and "INSERT INTO step05_probe" in events[2][1]


def test_transaction_rejects_session_with_autobegun_transaction(
    migrated_database: tuple[Engine, Path],
) -> None:
    engine, _ = migrated_database
    with Session(engine) as session:
        session.execute(text("SELECT 1"))
        with pytest.raises(TransactionStateError):
            with transaction(session, immediate=True):
                pytest.fail("an already-used Session must not begin a write unit")
        session.rollback()
