"""公开论坛真实SQLite/HTTP、稳定分页、深层回复及一致读快照验收。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import ForumComment, ForumLike, ForumPost, User, UserProfile
from app.schemas.common import PageParams
from app.services.public_forum import read_comments, read_likes, read_post, read_posts

BASE = "/api/index/forum/posts"
CREATED = datetime(2026, 11, 28, 8, 30, 12, 123456, tzinfo=UTC)
LONG_CONTENT = "汉😀" * 200 + "正文末尾不得进入摘要"
SUMMARY_FIELDS = {
    "postId",
    "userId",
    "authorNickname",
    "title",
    "excerpt",
    "likeCount",
    "commentCount",
    "createdAt",
    "status",
}
DETAIL_FIELDS = (SUMMARY_FIELDS - {"excerpt"}) | {"content"}
COMMENT_FIELDS = {
    "commentId",
    "postId",
    "userId",
    "authorNickname",
    "parentId",
    "content",
    "createdAt",
    "status",
}
LIKE_FIELDS = {"likeId", "postId", "userId", "authorNickname", "createdAt"}


@pytest.fixture
def public_forum(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as session:
        session.add_all(
            User(
                user_id=user_id,
                role_id=3,
                username=f"PublicWriter{user_id}",
                real_name="公开昵称" if user_id == 1 else None,
                phone=f"1380000000{user_id}",
                password="合成不可登录论坛散列",
                status=0 if user_id == 3 else 1,
            )
            for user_id in (1, 2, 3)
        )
        session.flush()
        session.add(UserProfile(user_id=1, intro="私人档案不应进入公共响应", height_cm_x100=17500))
        session.add_all(
            [
                ForumPost(
                    post_id=1,
                    user_id=1,
                    title="长正文",
                    content=LONG_CONTENT,
                    created_at=CREATED,
                    like_count=3,
                    comment_count=9,
                ),
                ForumPost(
                    post_id=2,
                    user_id=2,
                    title="同时间低id",
                    content="第二帖正文",
                    created_at=CREATED + timedelta(seconds=1),
                ),
                ForumPost(
                    post_id=3,
                    user_id=1,
                    title="隐藏帖",
                    content="隐藏正文不得公开",
                    created_at=CREATED + timedelta(days=1),
                    status=0,
                ),
                ForumPost(
                    post_id=4,
                    user_id=3,
                    title="停用作者仍展示",
                    content="停用作者历史正文",
                    created_at=CREATED + timedelta(seconds=1),
                ),
                ForumPost(
                    post_id=5,
                    user_id=1,
                    title="纯文本展示",
                    content="<script>synthetic()</script>",
                    created_at=CREATED,
                ),
            ]
        )
        session.flush()
        for comment_id in range(1, 10):
            session.add(
                ForumComment(
                    comment_id=comment_id,
                    post_id=1,
                    user_id=(comment_id % 3) + 1,
                    parent_id=None if comment_id == 1 else comment_id - 1,
                    content=f"深层评论{comment_id}",
                    created_at=CREATED,
                    status=0 if comment_id == 1 else 1,
                )
            )
            session.flush()
        session.add_all(
            [
                ForumComment(
                    comment_id=10,
                    post_id=1,
                    user_id=1,
                    content="更早的评论",
                    created_at=CREATED - timedelta(seconds=1),
                ),
                ForumComment(
                    comment_id=20,
                    post_id=2,
                    user_id=1,
                    content="其他帖评论",
                    created_at=CREATED,
                ),
                ForumComment(
                    comment_id=30,
                    post_id=3,
                    user_id=1,
                    content="隐藏帖评论",
                    created_at=CREATED,
                ),
                ForumLike(like_id=10, post_id=1, user_id=1, created_at=CREATED),
                ForumLike(like_id=2, post_id=1, user_id=2, created_at=CREATED + timedelta(days=1)),
                ForumLike(like_id=7, post_id=1, user_id=3, created_at=CREATED - timedelta(days=1)),
                ForumLike(like_id=12, post_id=3, user_id=1, created_at=CREATED),
            ]
        )
        session.commit()
    engine.dispose()
    application = create_app(settings)
    with TestClient(application) as client:
        yield client, application


def _data(response: Any) -> Any:
    assert response.status_code == response.json()["code"] == 200
    assert set(response.json()) == {"code", "message", "data", "timestamp"}
    for marker in (
        "phone",
        "password",
        "profile",
        "authVersion",
        "usernameKey",
        "1380000000",
        "合成不可登录论坛散列",
        "私人档案不应进入公共响应",
    ):
        assert marker not in response.text
    return response.json()["data"]


def _error(response: Any, status: int) -> None:
    assert response.status_code == response.json()["code"] == status
    assert set(response.json()) == {"code", "message", "data", "timestamp"}


def test_posts_are_public_projected_summaries_with_sql_excerpt_and_stable_order(
    public_forum: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_forum
    first = _data(client.get(BASE, params={"size": 2}))
    second = _data(client.get(BASE, params={"size": 2, "page": 2}))
    assert (first["total"], first["totalPages"], first["page"], first["size"]) == (4, 2, 1, 2)
    assert [row["postId"] for row in first["records"] + second["records"]] == [4, 2, 5, 1]
    assert all(set(row) == SUMMARY_FIELDS for row in first["records"] + second["records"])
    long_post = second["records"][1]
    assert long_post["excerpt"] == LONG_CONTENT[:200] and len(long_post["excerpt"]) == 200
    assert long_post["createdAt"] == "2026-11-28T08:30:12.123456Z"
    assert long_post["likeCount"] == 3 and long_post["commentCount"] == 9
    assert first["records"][0]["authorNickname"] == "PublicWriter3"
    assert long_post["authorNickname"] == "公开昵称"
    assert _data(client.get(BASE, params={"page": 3, "size": 2}))["records"] == []


@pytest.mark.parametrize("post_id", [1, 2, 4, 5])
def test_public_details_keep_full_content_and_safe_nickname_without_nested_relations(
    public_forum: tuple[TestClient, FastAPI], post_id: int
) -> None:
    client, _ = public_forum
    data = _data(client.get(f"{BASE}/{post_id}"))
    assert set(data) == DETAIL_FIELDS and data["postId"] == post_id
    if post_id == 1:
        assert data["content"] == LONG_CONTENT and data["authorNickname"] == "公开昵称"
    elif post_id == 4:
        assert data["authorNickname"] == "PublicWriter3"
    elif post_id == 5:
        assert data["content"] == "<script>synthetic()</script>"


@pytest.mark.parametrize("post_id", [3, 999, 9223372036854775807])
@pytest.mark.parametrize("suffix", ["", "/comments", "/likes"])
def test_hidden_or_missing_posts_never_expose_details_comments_or_likes(
    public_forum: tuple[TestClient, FastAPI], post_id: int, suffix: str
) -> None:
    client, _ = public_forum
    response = client.get(f"{BASE}/{post_id}{suffix}")
    _error(response, 404)
    assert "隐藏" not in response.text


def test_comments_flatten_all_depths_and_keep_children_of_hidden_or_out_of_page_parents(
    public_forum: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_forum
    records: list[dict[str, Any]] = []
    for page in range(1, 6):
        data = _data(client.get(f"{BASE}/1/comments", params={"size": 2, "page": page}))
        assert data["total"] == 9 and data["totalPages"] == 5
        records.extend(data["records"])
    assert [row["commentId"] for row in records] == [10, 2, 3, 4, 5, 6, 7, 8, 9]
    assert records[1]["parentId"] == 1  # 隐藏父评论不影响可见子评论。
    assert records[2]["parentId"] == 2  # 父评论在前一页，仍返回当前子评论。
    assert records[-1]["parentId"] == 8 and records[-1]["content"] == "深层评论9"
    assert all(row["status"] == 1 and set(row) == COMMENT_FIELDS for row in records)
    assert any(row["authorNickname"] == "PublicWriter3" for row in records)
    assert all(row["postId"] == 1 for row in records)


def test_likes_are_flat_safe_nicknames_sorted_by_id_and_keep_disabled_authors(
    public_forum: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_forum
    first = _data(client.get(f"{BASE}/1/likes", params={"size": 2}))
    second = _data(client.get(f"{BASE}/1/likes", params={"size": 2, "page": 2}))
    rows = first["records"] + second["records"]
    assert [row["likeId"] for row in rows] == [2, 7, 10]
    assert [row["authorNickname"] for row in rows] == ["PublicWriter2", "PublicWriter3", "公开昵称"]
    assert all(set(row) == LIKE_FIELDS for row in rows)
    assert first["total"] == 3 and first["totalPages"] == 2


@pytest.mark.parametrize("suffix", ["/5/comments", "/5/likes"])
def test_visible_post_empty_children_are_a_valid_empty_page(
    public_forum: tuple[TestClient, FastAPI], suffix: str
) -> None:
    client, _ = public_forum
    assert _data(client.get(BASE + suffix)) == {
        "records": [],
        "total": 0,
        "totalPages": 0,
        "page": 1,
        "size": 10,
    }


@pytest.mark.parametrize("suffix", ["", "/1", "/1/comments", "/1/likes"])
def test_public_forum_ignores_stale_or_malformed_tokens(
    public_forum: tuple[TestClient, FastAPI], suffix: str
) -> None:
    client, _ = public_forum
    assert _data(client.get(BASE + suffix, headers={"Authorization": "Bearer stale.synthetic"}))


@pytest.mark.parametrize("suffix", ["", "/1/comments", "/1/likes"])
@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"size": 0}, {"size": 201}, {"page": "1.5"}, {"sort": "postId"}, {"status": 0}],
)
def test_public_forum_rejects_invalid_or_uncontracted_query_parameters(
    public_forum: tuple[TestClient, FastAPI], suffix: str, params: dict[str, Any]
) -> None:
    client, _ = public_forum
    _error(client.get(BASE + suffix, params=params), 400)


@pytest.mark.parametrize("suffix", ["", "/comments", "/likes"])
@pytest.mark.parametrize("post_id", ["0", "-1", "abc", "1.5", "9223372036854775808"])
def test_public_forum_rejects_invalid_path_ids(
    public_forum: tuple[TestClient, FastAPI], suffix: str, post_id: str
) -> None:
    client, _ = public_forum
    _error(client.get(f"{BASE}/{post_id}{suffix}"), 400)


@pytest.mark.parametrize("suffix", ["", "/1/comments", "/1/likes"])
def test_unbounded_legal_page_number_never_overflows_sqlite_offset(
    public_forum: tuple[TestClient, FastAPI], suffix: str
) -> None:
    client, _ = public_forum
    data = _data(client.get(BASE + suffix, params={"page": str(10**30), "size": 200}))
    assert data["records"] == [] and data["page"] == 10**30 and data["total"] > 0


@contextmanager
def _queries(engine: Engine) -> Iterator[list[str]]:
    statements: list[str] = []

    def record(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    def record_commit(connection: Any) -> None:
        statements.append("COMMIT")

    event.listen(engine, "before_cursor_execute", record)
    event.listen(engine, "commit", record_commit)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)
        event.remove(engine, "commit", record_commit)


@pytest.mark.parametrize("kind", ["posts", "comments", "likes"])
def test_forum_queries_are_projected_selects_with_bounded_query_count_and_no_commit(
    public_forum: tuple[TestClient, FastAPI], kind: str
) -> None:
    _, application = public_forum
    engine: Engine = application.state.engine
    query_counts: list[int] = []
    for size in (1, 200):
        with _queries(engine) as statements, Session(engine) as session:
            params = PageParams(size=size)
            if kind == "posts":
                total = read_posts(session, params).total
            elif kind == "comments":
                total = read_comments(session, 1, params).total
            else:
                total = read_likes(session, 1, params).total
            assert total > 0 and not session.identity_map
        selects = [
            statement for statement in statements if statement.lstrip().upper().startswith("SELECT")
        ]
        query_counts.append(len(selects))
        assert all(
            token not in statement.lower()
            for statement in selects
            for token in ("password", "phone", "sys_user_profile", "auth_version", "username_key")
        )
        assert any("LIMIT" in statement and "OFFSET" in statement for statement in selects)
        assert not any(
            statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "COMMIT"))
            for statement in statements
        )
        if kind == "posts":
            assert any("substr(t_forum_post.content" in statement for statement in selects)
            assert all(" t_forum_post.content," not in statement for statement in selects)
    assert query_counts == ([2, 2] if kind == "posts" else [3, 3])


@pytest.mark.parametrize("kind", ["comments", "likes"])
def test_post_visibility_and_child_page_share_one_wal_read_snapshot(
    public_forum: tuple[TestClient, FastAPI], settings: Settings, kind: str
) -> None:
    client, application = public_forum
    reader_engine: Engine = application.state.engine
    writer_engine = create_sqlite_engine(settings.database_path)
    mutated = False

    def mutate_after_visibility_select(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        nonlocal mutated
        if mutated or not statement.startswith("SELECT t_forum_post.post_id "):
            return
        mutated = True
        # 读事务已建立快照；独立连接提交隐藏/删除，当前分页仍须按原快照一致读取。
        with writer_engine.begin() as writer:
            writer.exec_driver_sql("UPDATE t_forum_post SET status=0 WHERE post_id=1")
            if kind == "comments":
                writer.exec_driver_sql("UPDATE t_forum_comment SET status=0 WHERE post_id=1")
            else:
                writer.exec_driver_sql("DELETE FROM t_forum_like WHERE post_id=1")

    event.listen(reader_engine, "after_cursor_execute", mutate_after_visibility_select)
    try:
        data = _data(client.get(f"{BASE}/1/{kind}"))
    finally:
        event.remove(reader_engine, "after_cursor_execute", mutate_after_visibility_select)
        writer_engine.dispose()
    assert mutated and data["total"] == (9 if kind == "comments" else 3)
    assert len(data["records"]) == data["total"]
    _error(client.get(f"{BASE}/1/{kind}"), 404)


def test_forum_openapi_matches_real_safe_shapes_and_400_validation(
    public_forum: tuple[TestClient, FastAPI],
) -> None:
    client, _ = public_forum
    schema = client.get("/openapi.json").json()
    for path in (BASE, BASE + "/{postId}", BASE + "/{postId}/comments", BASE + "/{postId}/likes"):
        operation = schema["paths"][path]["get"]
        assert "200" in operation["responses"]
        assert "400" in operation["responses"] and "422" not in operation["responses"]
    components = schema["components"]["schemas"]
    assert set(components["PostSummary"]["properties"]) == SUMMARY_FIELDS
    assert set(components["PostDetail"]["properties"]) == DETAIL_FIELDS
    assert set(components["Comment"]["properties"]) == COMMENT_FIELDS
    assert set(components["PostLike"]["properties"]) == LIKE_FIELDS


def test_read_services_return_detached_safe_values_without_writing_or_autoloading_profiles(
    public_forum: tuple[TestClient, FastAPI],
) -> None:
    _, application = public_forum
    with Session(application.state.engine) as session:
        detail = read_post(session, 1)
        assert detail.content == LONG_CONTENT and not session.identity_map
        assert session.scalar(select(func.count()).select_from(ForumPost)) == 5
        assert session.scalar(select(func.count()).select_from(ForumComment)) == 12
        assert session.scalar(select(func.count()).select_from(ForumLike)) == 4
