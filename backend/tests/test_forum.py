"""论坛本人历史、安全写入与计数的真实SQLite/HTTP验收。"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_setup.catalog import init_catalog
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.main import create_app
from app.models import (
    ForumComment,
    ForumLike,
    ForumPost,
    Permission,
    RolePermission,
    User,
    UserProfile,
)

ME = "/api/me/forum"
FORUM = "/api/forum/posts"
CREATED = datetime(2026, 11, 1, 3, 4, 5, 123456, tzinfo=UTC)
POST_FIELDS = {
    "postId",
    "userId",
    "authorNickname",
    "title",
    "content",
    "likeCount",
    "commentCount",
    "createdAt",
    "status",
}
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
LIKE_FIELDS = {"likeId", "postId", "userId", "createdAt", "postTitle"}
OPERATIONS = [
    ("GET", ME + "/posts", None),
    ("GET", ME + "/comments", None),
    ("GET", ME + "/likes", None),
    ("GET", ME + "/like-status?postIds=1,2", None),
    ("POST", FORUM, {"title": "合成新帖", "content": "合成正文"}),
    ("POST", FORUM + "/1/comments", {"content": "合成评论"}),
    ("PUT", FORUM + "/1/like", None),
    ("DELETE", FORUM + "/1/like", None),
]


@pytest.fixture
def forum_app(settings: Settings) -> Iterator[tuple[TestClient, FastAPI]]:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    with Session(engine) as session, session.begin():
        session.add_all(
            User(
                user_id=i,
                role_id=r,
                username=f"SyntheticForum{i}",
                real_name="公开合成昵称" if i == 3 else None,
                password="合成不可登录论坛写入散列",
                phone=f"1380000000{i}",
                status=1,
                auth_version=1,
            )
            for i, r in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 3))
        )
        session.flush()
        session.add(UserProfile(user_id=3, intro="完整私人档案不能进入论坛响应"))
        session.add_all(
            [
                ForumPost(
                    post_id=1,
                    user_id=3,
                    title="本人公开一",
                    content="完整合成正文一",
                    like_count=1,
                    comment_count=2,
                    created_at=CREATED,
                ),
                ForumPost(
                    post_id=2,
                    user_id=3,
                    title="本人公开二",
                    content="完整合成正文二",
                    created_at=CREATED,
                ),
                ForumPost(
                    post_id=3,
                    user_id=3,
                    title="本人隐藏三",
                    content="本人隐藏正文",
                    status=0,
                    like_count=1,
                    comment_count=1,
                    created_at=CREATED - timedelta(days=1),
                ),
                ForumPost(
                    post_id=4,
                    user_id=5,
                    title="他人公开四",
                    content="他人公开正文",
                    like_count=1,
                    created_at=CREATED + timedelta(days=1),
                ),
            ]
        )
        session.flush()
        session.add(
            ForumComment(
                comment_id=1, post_id=1, user_id=3, content="本人评论一", created_at=CREATED
            )
        )
        session.flush()
        session.add_all(
            [
                ForumComment(
                    comment_id=2,
                    post_id=1,
                    user_id=5,
                    parent_id=1,
                    content="他人回复二",
                    created_at=CREATED,
                ),
                ForumComment(
                    comment_id=3,
                    post_id=1,
                    user_id=3,
                    content="本人隐藏评论三",
                    status=0,
                    created_at=CREATED,
                ),
                ForumComment(
                    comment_id=4,
                    post_id=3,
                    user_id=3,
                    content="隐藏帖内本人评论四",
                    created_at=CREATED,
                ),
                ForumLike(like_id=1, post_id=1, user_id=3, created_at=CREATED),
                ForumLike(like_id=3, post_id=3, user_id=3, created_at=CREATED),
                ForumLike(like_id=5, post_id=4, user_id=5, created_at=CREATED),
            ]
        )
    engine.dispose()
    app = create_app(settings)
    with TestClient(app) as client:
        yield client, app


def _headers(settings: Settings, user_id: int = 3, *, expired: bool = False) -> dict[str, str]:
    now = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2 if expired else 0)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "userId": user_id,
            "jti": str(uuid.uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authVersion": 1,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return {"Authorization": "Bearer " + token}


def _data(response: Response, status: int = 200) -> Any:
    assert response.status_code == response.json()["code"] == status
    assert set(response.json()) == {"code", "message", "data", "timestamp"}
    assert response.json()["timestamp"].endswith("Z")
    for marker in (
        "password",
        "authVersion",
        "usernameKey",
        "1380000000",
        "合成不可登录论坛写入散列",
        "完整私人档案不能进入论坛响应",
    ):
        assert marker not in response.text
    return response.json()["data"]


def _grants(app: FastAPI, role_id: int, codes: set[str]) -> None:
    with Session(app.state.engine) as session, session.begin():
        session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        ids = list(
            session.scalars(select(Permission.id).where(Permission.permission_code.in_(codes)))
        )
        assert len(ids) == len(codes)
        session.add_all(RolePermission(role_id=role_id, permission_id=value) for value in ids)


@pytest.mark.parametrize(
    ("path", "identifier", "expected", "fields"),
    [
        ("posts", "postId", [3, 2, 1], POST_FIELDS),
        ("comments", "commentId", [4, 3, 1], COMMENT_FIELDS),
        ("likes", "likeId", [3, 1], LIKE_FIELDS),
    ],
)
def test_own_history_is_complete_safe_paged_and_keeps_hidden_content(
    forum_app: tuple[TestClient, FastAPI],
    settings: Settings,
    path: str,
    identifier: str,
    expected: list[int],
    fields: set[str],
) -> None:
    client, _ = forum_app
    records = []
    for page in range(1, len(expected) + 1):
        data = _data(
            client.get(
                ME + "/" + path, params={"page": page, "size": 1}, headers=_headers(settings)
            )
        )
        assert (data["total"], data["totalPages"], data["page"], data["size"]) == (
            len(expected),
            len(expected),
            page,
            1,
        )
        records.extend(data["records"])
    assert [row[identifier] for row in records] == expected
    assert all(set(row) == fields and row["userId"] == 3 for row in records)
    if path in {"posts", "comments"}:
        assert any(row["status"] == 0 for row in records)
        assert all(row["authorNickname"] == "公开合成昵称" for row in records)
    else:
        assert records[0]["postTitle"] == "本人隐藏三"
    huge = _data(
        client.get(
            ME + "/" + path, params={"page": 10**40, "size": 200}, headers=_headers(settings)
        )
    )
    assert huge == {
        "records": [],
        "total": len(expected),
        "totalPages": 1,
        "page": 10**40,
        "size": 200,
    }


@pytest.mark.parametrize("user_id", [1, 2, 4, 5])
def test_personal_lists_never_return_other_user_history(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int
) -> None:
    client, _ = forum_app
    for path in ("posts", "comments", "likes"):
        data = _data(client.get(ME + "/" + path, headers=_headers(settings, user_id)))
        assert data["total"] == (1 if user_id == 5 else 0)
        assert all(row["userId"] == user_id for row in data["records"])


@pytest.mark.parametrize(("method", "path", "payload"), OPERATIONS)
@pytest.mark.parametrize("credential", ["anonymous", "malformed", "expired"])
def test_all_forum_operations_require_valid_session(
    forum_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    credential: str,
) -> None:
    client, _ = forum_app
    headers = (
        {}
        if credential == "anonymous"
        else (
            {"Authorization": "Bearer malformed.synthetic"}
            if credential == "malformed"
            else _headers(settings, expired=True)
        )
    )
    _data(client.request(method, path, json=payload, headers=headers), 401)


@pytest.mark.parametrize(
    ("user_id", "role_id", "grant", "legacy_status"),
    [
        (1, 1, "admin:select", 403),
        (1, 1, "profile:all", 200),
        (2, 2, "manager:select", 200),
        (2, 2, "member:select", 403),
        (3, 3, "member:select", 200),
        (3, 3, "manager:select", 403),
        (4, 4, "member:select", 200),
        (4, 4, "manager:select", 403),
    ],
)
def test_personal_history_uses_exact_resource_read_permissions(
    forum_app: tuple[TestClient, FastAPI],
    settings: Settings,
    user_id: int,
    role_id: int,
    grant: str,
    legacy_status: int,
) -> None:
    client, app = forum_app
    _grants(app, role_id, {grant})
    headers = _headers(settings, user_id)
    for path in ("posts", "comments"):
        _data(client.get(ME + "/" + path, headers=headers), 200 if grant == "profile:all" else 403)
    _data(client.get(ME + "/likes", headers=headers), legacy_status)
    _data(client.get(ME + "/like-status?postIds=1,2", headers=headers), legacy_status)


@pytest.mark.parametrize(("user_id", "role_id"), [(1, 1), (2, 2), (3, 3), (4, 4)])
def test_each_specialized_write_is_independent_from_read_and_other_write_grants(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, user_id: int, role_id: int
) -> None:
    client, app = forum_app
    headers = _headers(settings, user_id)
    _grants(app, role_id, {"profile:post:create"})
    _data(client.get(ME + "/posts", headers=headers), 403)
    _data(client.post(FORUM, json={"title": "仅发帖权", "content": "合成正文"}, headers=headers))
    _data(client.post(FORUM + "/1/comments", json={"content": "无评论权"}, headers=headers), 403)
    _data(client.put(FORUM + "/1/like", headers=headers), 403)
    _grants(app, role_id, {"profile:comment:create"})
    _data(client.post(FORUM + "/1/comments", json={"content": "仅评论权"}, headers=headers))
    _data(
        client.post(FORUM, json={"title": "无发帖权", "content": "合成正文"}, headers=headers), 403
    )
    _grants(app, role_id, {"profile:like:write"})
    _data(client.get(ME + "/likes", headers=headers), 403)
    _data(client.put(FORUM + "/1/like", headers=headers))
    _data(client.delete(FORUM + "/1/like", headers=headers))
    _grants(app, role_id, {"profile:all"})
    for method, path, payload in OPERATIONS[4:]:
        _data(client.request(method, path, json=payload, headers=headers), 403)


def test_create_post_has_trusted_author_trimmed_plain_text_and_default_counts(
    forum_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, app = forum_app
    data = _data(
        client.post(
            FORUM,
            json={"title": "  新帖标题  ", "content": "  第一行\n<script>纯文本</script>\n  "},
            headers=_headers(settings),
        )
    )
    assert set(data) == POST_FIELDS
    assert (
        data["userId"],
        data["authorNickname"],
        data["title"],
        data["content"],
        data["status"],
        data["likeCount"],
        data["commentCount"],
    ) == (3, "公开合成昵称", "新帖标题", "第一行\n<script>纯文本</script>", 1, 0, 0)
    with Session(app.state.engine) as session:
        post = session.get(ForumPost, data["postId"])
        assert post is not None and post.user_id == 3 and post.title == "新帖标题"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": "标题"},
        {"content": "正文"},
        {"title": None, "content": "正文"},
        {"title": "标题", "content": None},
        {"title": "  ", "content": "正文"},
        {"title": "标题", "content": "\n\t "},
        {"title": 12, "content": "正文"},
        {"title": "标题", "content": 12},
        {"title": "x" * 256, "content": "正文"},
        {"title": "标题", "content": "x" * 20001},
        {"title": "标题", "content": "😀" * 16384},
        {"title": "标题", "content": "正文", "userId": 5},
        {"title": "标题", "content": "正文", "status": 0},
        {"title": "标题", "content": "正文", "likeCount": 100},
        {"title": "标题", "content": "正文", "commentCount": 100},
        {"title": "标题", "content": "正文", "postId": 8},
        {"title": "标题", "content": "正文", "createdAt": CREATED.isoformat()},
    ],
)
def test_create_post_rejects_bad_text_or_identity_state_count_injection_without_writing(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, payload: dict[str, Any]
) -> None:
    client, app = forum_app
    _data(client.post(FORUM, json=payload, headers=_headers(settings)), 400)
    with Session(app.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(ForumPost)) == 4


@pytest.mark.parametrize("content", ["x" * 20000, "😀" * 16383])
def test_post_accepts_exact_text_character_or_utf8_byte_boundary(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, content: str
) -> None:
    client, _ = forum_app
    data = _data(
        client.post(
            FORUM, json={"title": "x" * 255, "content": content}, headers=_headers(settings)
        )
    )
    assert data["content"] == content and data["title"] == "x" * 255


@pytest.mark.parametrize("parent_mode", ["missing", "null", "reply"])
def test_comment_uses_path_post_trusted_author_and_updates_visible_count(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, parent_mode: str
) -> None:
    client, app = forum_app
    payload: dict[str, Any] = {"content": "  合成新评论  "}
    if parent_mode != "missing":
        payload["parentId"] = 1 if parent_mode == "reply" else None
    data = _data(client.post(FORUM + "/1/comments", json=payload, headers=_headers(settings)))
    assert set(data) == COMMENT_FIELDS
    assert data["postId"] == 1 and data["userId"] == 3 and data["content"] == "合成新评论"
    assert data["parentId"] == (1 if parent_mode == "reply" else None) and data["status"] == 1
    with Session(app.state.engine) as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.comment_count == 3
        assert (
            session.scalar(
                select(func.count())
                .select_from(ForumComment)
                .where(ForumComment.post_id == 1, ForumComment.status == 1)
            )
            == 3
        )


def test_deep_comments_remain_publicly_reachable_across_parent_pages(
    forum_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = forum_app
    parent = 2
    created = []
    for depth in range(8):
        data = _data(
            client.post(
                FORUM + "/1/comments",
                json={"parentId": parent, "content": f"深层合成回复{depth}"},
                headers=_headers(settings),
            )
        )
        created.append(data["commentId"])
        assert data["parentId"] == parent
        parent = data["commentId"]
    records = []
    for page in range(1, 11):
        records.extend(
            _data(
                client.get("/api/index/forum/posts/1/comments", params={"page": page, "size": 1})
            )["records"]
        )
    assert all(identifier in {row["commentId"] for row in records} for identifier in created)


@pytest.mark.parametrize(
    ("post_id", "payload", "status"),
    [
        (1, {}, 400),
        (1, {"content": None}, 400),
        (1, {"content": "  "}, 400),
        (1, {"content": "x" * 20001}, 400),
        (1, {"content": "😀" * 16384}, 400),
        (1, {"content": "回复", "parentId": 0}, 400),
        (1, {"content": "回复", "parentId": True}, 400),
        (1, {"content": "回复", "parentId": 1.0}, 400),
        (1, {"content": "回复", "parentId": "1"}, 400),
        (1, {"content": "回复", "parentId": 2**63}, 400),
        (1, {"content": "回复", "parentId": 999}, 404),
        (1, {"content": "回复", "parentId": 3}, 404),
        (1, {"content": "回复", "parentId": 4}, 400),
        (3, {"content": "回复"}, 404),
        (999, {"content": "回复"}, 404),
        (1, {"content": "回复", "userId": 5}, 400),
        (1, {"content": "回复", "postId": 4}, 400),
        (1, {"content": "回复", "status": 0}, 400),
    ],
)
def test_comment_rejects_bad_input_hidden_missing_or_cross_post_parent_without_increment(
    forum_app: tuple[TestClient, FastAPI],
    settings: Settings,
    post_id: int,
    payload: dict[str, Any],
    status: int,
) -> None:
    client, app = forum_app
    _data(
        client.post(FORUM + f"/{post_id}/comments", json=payload, headers=_headers(settings)),
        status,
    )
    with Session(app.state.engine) as session:
        post = session.get(ForumPost, 1)
        assert post is not None and post.comment_count == 2
        assert session.scalar(select(func.count()).select_from(ForumComment)) == 4


def test_like_put_delete_preserve_identity_and_count_only_real_relation_changes(
    forum_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, app = forum_app
    headers = _headers(settings)
    with Session(app.state.engine) as session:
        row = session.get(ForumLike, 1)
        assert row is not None
        saved = row.like_id, row.created_at
    for _ in range(2):
        assert _data(client.put(FORUM + "/1/like", headers=headers)) == {
            "postId": 1,
            "liked": True,
            "likeCount": 1,
        }
    with Session(app.state.engine) as session:
        row = session.get(ForumLike, 1)
        assert row is not None and (row.like_id, row.created_at) == saved
    for _ in range(2):
        assert _data(client.delete(FORUM + "/1/like", headers=headers)) == {
            "postId": 1,
            "liked": False,
            "likeCount": 0,
        }
    for _ in range(2):
        assert _data(client.put(FORUM + "/4/like", headers=headers)) == {
            "postId": 4,
            "liked": True,
            "likeCount": 2,
        }
    for _ in range(2):
        assert _data(client.delete(FORUM + "/4/like", headers=headers)) == {
            "postId": 4,
            "liked": False,
            "likeCount": 1,
        }
    with Session(app.state.engine) as session:
        other = session.get(ForumLike, 5)
        assert other is not None and other.user_id == 5
        assert (
            session.scalar(
                select(func.count()).select_from(ForumLike).where(ForumLike.post_id == 4)
            )
            == 1
        )


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("post_id", [3, 999, 2**63 - 1])
def test_like_write_requires_public_post_even_for_idempotent_delete(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, method: str, post_id: int
) -> None:
    client, app = forum_app
    _data(client.request(method, FORUM + f"/{post_id}/like", headers=_headers(settings)), 404)
    with Session(app.state.engine) as session:
        assert session.get(ForumLike, 3) is not None


def test_like_status_is_bounded_ordered_current_owner_and_hides_hidden_posts(
    forum_app: tuple[TestClient, FastAPI], settings: Settings
) -> None:
    client, _ = forum_app
    data = _data(
        client.get(
            ME + "/like-status", params={"postIds": "4,3,2,1,999"}, headers=_headers(settings)
        )
    )
    assert data == {
        "records": [{"postId": value, "liked": value == 1} for value in [4, 3, 2, 1, 999]]
    }
    data = _data(
        client.get(
            ME + "/like-status",
            params={"postIds": ",".join(map(str, range(100, 300)))},
            headers=_headers(settings),
        )
    )
    assert data == {"records": [{"postId": value, "liked": False} for value in range(100, 300)]}


@pytest.mark.parametrize(
    "ids",
    [
        None,
        "",
        "0",
        "-1",
        "1.0",
        "true",
        "1,1",
        "1,01",
        "1,",
        ",1",
        "1,,2",
        "1, 2",
        "１",
        "9223372036854775808",
        ",".join(map(str, range(1, 202))),
    ],
)
def test_like_status_rejects_missing_duplicate_or_bad_numeric_ids(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, ids: str | None
) -> None:
    client, _ = forum_app
    _data(
        client.get(
            ME + "/like-status",
            params={} if ids is None else {"postIds": ids},
            headers=_headers(settings),
        ),
        400,
    )


@pytest.mark.parametrize(("method", "path", "payload"), OPERATIONS)
def test_all_routes_reject_unknown_and_duplicate_query(
    forum_app: tuple[TestClient, FastAPI],
    settings: Settings,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
) -> None:
    client, _ = forum_app
    for query in ("userId=5", "unknown=1", "sort=postId"):
        _data(
            client.request(
                method,
                path + ("&" if "?" in path else "?") + query,
                json=payload,
                headers=_headers(settings),
            ),
            400,
        )
    query = "postIds=1&postIds=2" if "like-status" in path else "page=1&page=2"
    _data(
        client.request(
            method, path.split("?")[0] + "?" + query, json=payload, headers=_headers(settings)
        ),
        400,
    )


@pytest.mark.parametrize(
    "path",
    [
        ME + "/posts",
        ME + "/comments",
        ME + "/likes",
        ME + "/like-status?postIds=1",
        FORUM + "/1/like",
    ],
)
@pytest.mark.parametrize("body", [b"{}", b"null", b'{"userId":5}'])
def test_bodyless_reads_and_likes_reject_nonempty_body(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, path: str, body: bytes
) -> None:
    client, _ = forum_app
    for method in ["PUT", "DELETE"] if path.endswith("/like") else ["GET"]:
        _data(client.request(method, path, content=body, headers=_headers(settings)), 400)


@pytest.mark.parametrize("path", ["posts", "comments", "likes"])
@pytest.mark.parametrize(
    "query", ["page=0", "page=-1", "page=1.0", "page=true", "size=0", "size=201", "size=1.5"]
)
def test_personal_history_rejects_bad_pagination(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, path: str, query: str
) -> None:
    client, _ = forum_app
    _data(client.get(ME + "/" + path + "?" + query, headers=_headers(settings)), 400)


@pytest.mark.parametrize("identifier", ["0", "-1", "1.0", "true", "１２", "9223372036854775808"])
def test_write_post_path_requires_positive_sqlite_id(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, identifier: str
) -> None:
    client, _ = forum_app
    headers = _headers(settings)
    _data(
        client.post(FORUM + f"/{identifier}/comments", json={"content": "评论"}, headers=headers),
        400,
    )
    for method in ("PUT", "DELETE"):
        _data(client.request(method, FORUM + f"/{identifier}/like", headers=headers), 400)


@pytest.mark.parametrize("path", ["posts", "comments", "likes"])
def test_personal_lists_are_real_sql_pages_without_n_plus_one_or_writes(
    forum_app: tuple[TestClient, FastAPI], settings: Settings, path: str
) -> None:
    client, app = forum_app
    counts = []
    for size in (1, 200):
        statements: list[str] = []

        def capture(
            connection: Any,
            cursor: Any,
            statement: str,
            parameters: Any,
            context: Any,
            executemany: bool,
            captured: list[str] = statements,
        ) -> None:
            captured.append(" ".join(statement.upper().split()))

        event.listen(app.state.engine, "before_cursor_execute", capture)
        try:
            _data(client.get(ME + "/" + path, params={"size": size}, headers=_headers(settings)))
        finally:
            event.remove(app.state.engine, "before_cursor_execute", capture)
        assert any("COUNT(" in statement for statement in statements)
        assert any(" LIMIT " in statement and " OFFSET " in statement for statement in statements)
        assert not any(
            statement.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE"))
            for statement in statements
        )
        counts.append(sum(statement.startswith("SELECT") for statement in statements))
    assert counts[0] == counts[1]


def test_forum_openapi_has_exact_operations_safe_shapes_and_400_instead_of_422(
    forum_app: tuple[TestClient, FastAPI],
) -> None:
    client, _ = forum_app
    schema = client.get("/openapi.json").json()
    paths = {
        ME + "/posts": {"get"},
        ME + "/comments": {"get"},
        ME + "/likes": {"get"},
        ME + "/like-status": {"get"},
        FORUM: {"post"},
        FORUM + "/{postId}/comments": {"post"},
        FORUM + "/{postId}/like": {"put", "delete"},
    }
    for path, methods in paths.items():
        assert set(schema["paths"][path]) == methods
        for method in methods:
            operation = schema["paths"][path][method]
            assert {"200", "400", "401", "403"}.issubset(operation["responses"])
            assert "422" not in operation["responses"]
            assert ("requestBody" in operation) is (method == "post")
    assert set(schema["components"]["schemas"]["OwnLike"]["properties"]) == LIKE_FIELDS
