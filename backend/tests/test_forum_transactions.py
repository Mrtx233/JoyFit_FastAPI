"""论坛真实文件SQLite的锁内复验、计数原子性与双连接竞争。"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from time import monotonic
from typing import Any, Self
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.transactions import TransactionStateError
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.db.session import create_session_factory, get_write_session
from app.main import create_app
from app.models import (
    ForumComment,
    ForumLike,
    ForumPost,
    Permission,
    RolePermission,
    TokenRevocation,
    User,
)
from app.schemas.forum import CommentCreate, PostCreate
from app.services.auth import token_digest
from app.services.forum import create_comment, create_post, set_like


def _token(settings: Settings, user_id: int = 1) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "authVersion": 1,
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


@pytest.fixture
def forum_database(settings: Settings) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    factory = create_session_factory(engine)
    with factory() as session, session.begin():
        session.add_all(
            User(
                user_id=i,
                role_id=3,
                username=f"ForumWriter{i}",
                password="合成不可登录论坛事务夹具",
                status=1,
                auth_version=1,
            )
            for i in (1, 2)
        )
        session.flush()
        session.add_all(
            [
                ForumPost(post_id=1, user_id=1, title="合成主帖", content="合成主帖正文"),
                ForumPost(
                    post_id=2,
                    user_id=2,
                    title="合成父评论帖",
                    content="合成其他正文",
                    comment_count=1,
                ),
            ]
        )
        session.flush()
        session.add(ForumComment(comment_id=1, post_id=2, user_id=2, content="合成父评论"))
    yield engine, factory
    engine.dispose()


def _snapshot(factory: sessionmaker[Session]) -> tuple[list[Any], list[Any], list[Any]]:
    with factory() as session:
        posts = list(
            session.execute(
                select(
                    ForumPost.post_id,
                    ForumPost.user_id,
                    ForumPost.title,
                    ForumPost.content,
                    ForumPost.like_count,
                    ForumPost.comment_count,
                    ForumPost.status,
                ).order_by(ForumPost.post_id)
            )
        )
        comments = list(
            session.execute(
                select(
                    ForumComment.comment_id,
                    ForumComment.user_id,
                    ForumComment.post_id,
                    ForumComment.parent_id,
                    ForumComment.content,
                    ForumComment.status,
                ).order_by(ForumComment.comment_id)
            )
        )
        likes = list(
            session.execute(
                select(
                    ForumLike.like_id, ForumLike.user_id, ForumLike.post_id, ForumLike.created_at
                ).order_by(ForumLike.like_id)
            )
        )
        return posts, comments, likes


def _operation(operation: str, session: Session, token: str, settings: Settings) -> None:
    if operation == "post":
        result = create_post(
            session, token, settings, PostCreate(title="新合成帖子", content="新正文")
        )
        assert result.user_id == 1
    elif operation == "comment":
        comment = create_comment(session, token, settings, 1, CommentCreate(content="合成事务评论"))
        assert comment.post_id == 1
    else:
        liked = operation == "like"
        assert set_like(session, token, settings, 1, liked).liked is liked


def _http(client: TestClient, operation: str, token: str) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if operation == "post":
        return client.post(
            "/api/forum/posts", headers=headers, json={"title": "新合成帖", "content": "新正文"}
        )
    if operation == "comment":
        return client.post(
            "/api/forum/posts/1/comments", headers=headers, json={"content": "新评论"}
        )
    return client.request(
        "PUT" if operation == "like" else "DELETE", "/api/forum/posts/1/like", headers=headers
    )


@pytest.mark.parametrize("operation", ["post", "comment", "like", "unlike"])
@pytest.mark.parametrize("change", ["permission", "disabled", "version", "revoked", "expired"])
def test_forum_write_rechecks_identity_and_precise_grant_after_initial_guard(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    change: str,
) -> None:
    _, factory = forum_database
    token = _token(settings)
    if operation == "unlike":
        with factory() as session:
            set_like(session, token, settings, 1, True)
    original = _snapshot(factory)
    application = create_app(settings)

    class FutureDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp((datetime.now(UTC) + timedelta(hours=1)).timestamp(), tz)

    def mutate_then_write() -> Iterator[Session]:
        if change == "expired":
            monkeypatch.setattr("jwt.api_jwt.datetime", FutureDatetime)
        else:
            with factory() as mutator, mutator.begin():
                user = mutator.get(User, 1)
                assert user is not None
                if change == "permission":
                    code = {"post": "profile:post:create", "comment": "profile:comment:create"}.get(
                        operation, "profile:like:write"
                    )
                    permission_id = mutator.scalar(
                        select(Permission.id).where(Permission.permission_code == code)
                    )
                    mutator.execute(
                        delete(RolePermission).where(
                            RolePermission.role_id == 3,
                            RolePermission.permission_id == permission_id,
                        )
                    )
                elif change == "disabled":
                    user.status = 0
                elif change == "version":
                    user.auth_version += 1
                else:
                    mutator.add(
                        TokenRevocation(
                            token_hash=token_digest(token),
                            expires_at=datetime.now(UTC) + timedelta(minutes=10),
                        )
                    )
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_write
    with TestClient(application) as client:
        response = _http(client, operation, token)
    assert (
        response.status_code == response.json()["code"] == (403 if change == "permission" else 401)
    )
    assert _snapshot(factory) == original


@pytest.mark.parametrize("operation", ["comment", "like", "unlike"])
def test_forum_post_visibility_is_rechecked_on_new_connection_before_writing(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    _, factory = forum_database
    token = _token(settings)
    if operation == "unlike":
        with factory() as session:
            set_like(session, token, settings, 1, True)
    application = create_app(settings)

    def hide_then_write() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            post = mutator.get(ForumPost, 1)
            assert post is not None
            post.status = 0
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = hide_then_write
    with TestClient(application) as client:
        response = _http(client, operation, token)
    assert response.status_code == response.json()["code"] == 404
    with factory() as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.comment_count == 0
        assert post.like_count == int(operation == "unlike")


@pytest.mark.parametrize("change", ["hidden", "other_post"])
def test_parent_comment_is_rechecked_after_initial_guard(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    change: str,
) -> None:
    _, factory = forum_database
    application = create_app(settings)

    def mutate_then_write() -> Iterator[Session]:
        with factory() as mutator, mutator.begin():
            parent = mutator.get(ForumComment, 1)
            assert parent is not None
            if change == "hidden":
                parent.status = 0
            else:
                parent.post_id = 1
        with factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = mutate_then_write
    with TestClient(application) as client:
        response = client.post(
            "/api/forum/posts/2/comments",
            headers={"Authorization": f"Bearer {_token(settings)}"},
            json={"content": "不得落库", "parentId": 1},
        )
    assert response.status_code == response.json()["code"] == (404 if change == "hidden" else 400)
    with factory() as session:
        assert len(list(session.scalars(select(ForumComment)))) == 1


@pytest.mark.parametrize("operation", ["post", "comment", "like", "unlike"])
def test_forum_write_first_sql_is_immediate_and_auth_queries_follow(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    engine, factory = forum_database
    token = _token(settings)
    if operation == "unlike":
        with factory() as session:
            set_like(session, token, settings, 1, True)
    statements: list[str] = []

    def capture(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with factory() as session:
            _operation(operation, session, token, settings)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements[0] == "BEGIN IMMEDIATE"
    assert any(statement.startswith("SELECT sys_user.") for statement in statements[1:])


@pytest.mark.parametrize("operation", ["comment", "like", "unlike"])
@pytest.mark.parametrize("failure", ["relation", "counter", "commit"])
def test_forum_relation_and_counter_failures_roll_back_the_whole_transaction(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
    failure: str,
) -> None:
    engine, factory = forum_database
    token = _token(settings)
    if operation == "unlike":
        with factory() as session:
            set_like(session, token, settings, 1, True)
    original = _snapshot(factory)

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic forum precommit failure")

    def fail_sql(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        is_relation = (
            ("t_forum_comment" in statement and statement.startswith("INSERT"))
            if operation == "comment"
            else ("t_forum_like" in statement and statement.startswith(("INSERT", "DELETE")))
        )
        if (failure == "relation" and is_relation) or (
            failure == "counter" and statement.startswith("UPDATE t_forum_post")
        ):
            raise RuntimeError("synthetic forum SQL failure")

    listener = fail_commit if failure == "commit" else fail_sql
    event_name = "commit" if failure == "commit" else "before_cursor_execute"
    event.listen(engine, event_name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic forum"):
            _operation(operation, session, token, settings)
    finally:
        event.remove(engine, event_name, listener)
    assert _snapshot(factory) == original
    with factory() as session:
        _operation(operation, session, token, settings)


@pytest.mark.parametrize("failure", ["sql", "commit"])
def test_post_create_failure_does_not_leave_partial_new_post(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    failure: str,
) -> None:
    engine, factory = forum_database
    original = _snapshot(factory)

    def fail_commit(connection: Any) -> None:
        raise RuntimeError("synthetic post precommit failure")

    def fail_sql(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.startswith("INSERT INTO t_forum_post"):
            raise RuntimeError("synthetic post SQL failure")

    listener = fail_commit if failure == "commit" else fail_sql
    event_name = "commit" if failure == "commit" else "before_cursor_execute"
    event.listen(engine, event_name, listener)
    try:
        with factory() as session, pytest.raises(RuntimeError, match="synthetic post"):
            _operation("post", session, _token(settings), settings)
    finally:
        event.remove(engine, event_name, listener)
    assert _snapshot(factory) == original


def test_concurrent_same_user_likes_create_one_relation_and_increment_once(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = forum_database
    barrier = Barrier(2)
    token = _token(settings)

    def like() -> int:
        with factory() as session:
            barrier.wait(timeout=10)
            result = set_like(session, token, settings, 1, True)
            assert result.liked
            return result.like_count

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(lambda _: like(), range(2))) == [1, 1]
    original = _snapshot(factory)
    assert len(original[2]) == 1
    with factory() as session:
        set_like(session, token, settings, 1, True)
    assert _snapshot(factory) == original


def test_concurrent_unlikes_decrement_once_and_preserve_other_users_like(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = forum_database
    for user_id in (1, 2):
        with factory() as session:
            set_like(session, _token(settings, user_id), settings, 1, True)
    barrier = Barrier(2)
    token = _token(settings)

    def unlike() -> int:
        with factory() as session:
            barrier.wait(timeout=10)
            return set_like(session, token, settings, 1, False).like_count

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(lambda _: unlike(), range(2))) == [1, 1]
    state = _snapshot(factory)
    assert len(state[2]) == 1 and state[2][0][1] == 2
    with factory() as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.like_count == 1


def test_different_users_concurrent_likes_count_each_real_relation(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = forum_database
    barrier = Barrier(2)

    def like(user_id: int) -> int:
        with factory() as session:
            barrier.wait(timeout=10)
            return set_like(session, _token(settings, user_id), settings, 1, True).like_count

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(like, (1, 2))) == [1, 2]
    with factory() as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.like_count == 2
        assert len(list(session.scalars(select(ForumLike).where(ForumLike.post_id == 1)))) == 2


def test_concurrent_comments_preserve_both_records_and_increment_total_twice(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = forum_database
    barrier = Barrier(2)

    def comment(user_id: int) -> int:
        with factory() as session:
            barrier.wait(timeout=10)
            return create_comment(
                session,
                _token(settings, user_id),
                settings,
                1,
                CommentCreate(content=f"合成并发评论{user_id}"),
            ).comment_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert len(set(executor.map(comment, (1, 2)))) == 2
    with factory() as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.comment_count == 2
        assert (
            len(list(session.scalars(select(ForumComment).where(ForumComment.post_id == 1)))) == 2
        )


@pytest.mark.parametrize("first_state", [True, False])
def test_opposite_like_writes_wait_and_finish_in_serial_order_with_consistent_count(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    first_state: bool,
) -> None:
    engine, factory = forum_database
    token = _token(settings)
    if not first_state:
        with factory() as session:
            set_like(session, token, settings, 1, True)
    first_writing, allow_commit, second_attempted = Event(), Event(), Event()

    def pause_first(connection: Any) -> None:
        if not first_writing.is_set():
            first_writing.set()
            assert allow_commit.wait(timeout=10)

    def capture_second(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE" and first_writing.is_set():
            second_attempted.set()

    def write(state: bool) -> bool:
        with factory() as session:
            return set_like(session, token, settings, 1, state).liked

    event.listen(engine, "commit", pause_first)
    event.listen(engine, "before_cursor_execute", capture_second)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(write, first_state)
            assert first_writing.wait(timeout=10)
            second = executor.submit(write, not first_state)
            try:
                assert second_attempted.wait(timeout=10) and not second.done()
            finally:
                allow_commit.set()
            assert first.result(timeout=10) is first_state
            assert second.result(timeout=10) is not first_state
    finally:
        allow_commit.set()
        event.remove(engine, "commit", pause_first)
        event.remove(engine, "before_cursor_execute", capture_second)
    with factory() as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.like_count == int(not first_state)
        assert len(list(session.scalars(select(ForumLike).where(ForumLike.post_id == 1)))) == int(
            not first_state
        )


@pytest.mark.parametrize("operation", ["post", "comment", "like", "unlike"])
def test_busy_forum_write_is_bounded_503_without_retry_or_partial_changes(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    engine, factory = forum_database
    write_engine = create_sqlite_engine(settings.database_path)
    write_factory = create_session_factory(write_engine)
    attempts: list[str] = []

    def shorten_timeout(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA busy_timeout=50")

    def capture(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement == "BEGIN IMMEDIATE":
            attempts.append(statement)

    event.listen(write_engine, "connect", shorten_timeout)
    event.listen(write_engine, "before_cursor_execute", capture)
    application = create_app(settings)

    def own_writer() -> Iterator[Session]:
        with write_factory() as session:
            yield session

    application.dependency_overrides[get_write_session] = own_writer
    original = _snapshot(factory)
    try:
        with TestClient(application) as client, engine.connect() as locker:
            locker.execution_options(sqlite_begin_mode="IMMEDIATE")
            holding = locker.begin()
            started = monotonic()
            try:
                response = _http(client, operation, _token(settings))
            finally:
                holding.rollback()
            assert response.status_code == response.json()["code"] == 503
            assert monotonic() - started < 2 and attempts == ["BEGIN IMMEDIATE"]
            assert "locked" not in response.text and "t_forum_" not in response.text
            assert _snapshot(factory) == original
            assert _http(client, operation, _token(settings)).status_code == 200
    finally:
        write_engine.dispose()


@pytest.mark.parametrize("operation", ["post", "comment", "like", "unlike"])
def test_forum_service_rejects_already_started_authentication_session(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    operation: str,
) -> None:
    _, factory = forum_database
    original = _snapshot(factory)
    with factory() as session:
        assert session.get(User, 1) is not None
        with pytest.raises(TransactionStateError):
            _operation(operation, session, _token(settings), settings)
    assert _snapshot(factory) == original


@pytest.mark.parametrize("counter", ["like", "comment"])
def test_inconsistent_existing_counter_is_rejected_without_silent_repair_or_mutation(
    settings: Settings,
    forum_database: tuple[Engine, sessionmaker[Session]],
    counter: str,
) -> None:
    _, factory = forum_database
    with factory() as session, session.begin():
        post = session.get(ForumPost, 1)
        assert post is not None
        setattr(post, counter + "_count", 2)
    original = _snapshot(factory)
    with factory() as session, pytest.raises(ApiError) as failure:
        _operation(counter, session, _token(settings), settings)
    assert failure.value.status_code == 409
    assert _snapshot(factory) == original
