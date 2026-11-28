"""步骤10真实公共HTTP验收：正式临时SQLite、生产应用和合成业务边界。"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, date, datetime, timedelta
from importlib.metadata import version
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

import httpx  # noqa: E402
import jwt  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.data_setup.demo import init_demo  # noqa: E402
from app.db.engine import create_sqlite_engine  # noqa: E402
from app.db.migrations import migrate_database  # noqa: E402
from app.models import (  # noqa: E402
    Action,
    ActivityEvent,
    Course,
    CourseCategory,
    ForumComment,
    ForumLike,
    ForumPost,
    Slogan,
    Store,
    User,
)

_BASE = "/api/index"
_SPECIAL_NAME = "Step10%_\\Literal"
_SPECIAL_EQUIPMENT = "Machine_%\\Step10"
_LONG_CONTENT = "这是合成论坛正文，用于验证摘要字符限制与完整内容隔离。" * 12
_FUTURE = datetime(2035, 1, 1, tzinfo=UTC)
_POST_SUMMARY_KEYS = {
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
_SENSITIVE_KEYS = {
    "password",
    "usernameKey",
    "authVersion",
    "token",
    "phone",
    "birthday",
    "heightCm",
    "weightKg",
    "profile",
    "comments",
    "likeUserNicknames",
    "permissions",
}


class VerificationFailure(Exception):
    """固定阶段名，不携带请求、个人资料或底层错误。"""


def _require(condition: bool, stage: str) -> None:
    if not condition:
        raise VerificationFailure(stage)


def _json_response(response: httpx.Response, status: int, stage: str) -> dict[str, Any]:
    _require(response.status_code == status, stage)
    body: dict[str, Any] = response.json()
    _require(set(body) == {"code", "message", "data", "timestamp"}, stage)
    _require(body["code"] == status, stage)
    return body


def _assert_safe(value: Any) -> None:
    if isinstance(value, dict):
        _require(not (_SENSITIVE_KEYS & value.keys()), "公共数据字段白名单")
        for item in value.values():
            _assert_safe(item)
    elif isinstance(value, list):
        for item in value:
            _assert_safe(item)


def _prepare_database(settings: Settings) -> None:
    migrate_database(settings.database_path)
    # 每次生成独立密码，不读取本地环境凭据；演示种子使用生产BCrypt cost12。
    init_demo(settings.database_path, secrets.token_urlsafe(24))
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            users = list(session.scalars(select(User).order_by(User.user_id)))
            _require(len(users) >= 3, "合成演示基础数据")
            users[0].status = 0
            users[0].real_name = "合成停用作者"
            session.add_all(
                [
                    Slogan(
                        slogan_id=100, slogan_name="隐藏合成标语", slogan_content="不可见", status=0
                    ),
                    Store(
                        store_id=100,
                        store_name="合成停业门店",
                        store_type=2,
                        province_id=1,
                        province_name="过时的冗余省名",
                        is_operating=0,
                        store_lng=120.123456,
                        store_lat=30.123456,
                    ),
                    Action(
                        action_id=100,
                        action_name=_SPECIAL_NAME,
                        applicable_equipment=_SPECIAL_EQUIPMENT,
                        action_difficulty=3,
                        category_id=1,
                    ),
                    Action(
                        action_id=101,
                        action_name="Step10 Plain",
                        applicable_equipment="Machine Plain",
                        action_difficulty=2,
                        category_id=2,
                    ),
                    CourseCategory(category_id=100, category_name="隐藏合成课程分类", status=0),
                    ForumPost(
                        post_id=100,
                        user_id=users[1].user_id,
                        title="隐藏合成帖子",
                        content="隐藏帖子正文",
                        status=0,
                        created_at=_FUTURE,
                    ),
                    ForumPost(
                        post_id=101,
                        user_id=users[0].user_id,
                        title="合成长正文与历史作者帖子",
                        content=_LONG_CONTENT,
                        status=1,
                        like_count=2,
                        comment_count=5,
                        created_at=_FUTURE,
                    ),
                    ActivityEvent(
                        event_id=100,
                        title="合成已取消往期活动",
                        event_date=date(2020, 1, 1),
                        location="合成地点",
                        status="已取消",
                        description="仅供文字展示，不接受报名。",
                        created_at=_FUTURE,
                        updated_at=_FUTURE,
                    ),
                ]
            )
            session.flush()
            session.add_all(
                [
                    Course(
                        course_id=100, course_name="分类隐藏的合成课程", category_id=100, status=1
                    ),
                    Course(
                        course_id=101, course_name="自身隐藏的合成课程", category_id=1, status=0
                    ),
                    Course(
                        course_id=102,
                        course_name="可见合成难度三课程",
                        category_id=1,
                        course_difficulty=3,
                        status=1,
                    ),
                ]
            )
            parent_id: int | None = None
            for depth in range(5):
                comment = ForumComment(
                    comment_id=100 + depth,
                    post_id=101,
                    user_id=users[depth % 3].user_id,
                    parent_id=parent_id,
                    content=f"合成深层回复{depth + 1}",
                    status=1,
                    created_at=_FUTURE,
                )
                session.add(comment)
                session.flush()
                parent_id = comment.comment_id
            session.add_all(
                [
                    ForumComment(
                        comment_id=105,
                        post_id=101,
                        user_id=users[1].user_id,
                        content="隐藏合成评论",
                        status=0,
                        created_at=_FUTURE,
                    ),
                    ForumComment(
                        comment_id=106,
                        post_id=100,
                        user_id=users[1].user_id,
                        content="隐藏帖中的启用评论",
                        status=1,
                        created_at=_FUTURE,
                    ),
                    ForumLike(post_id=101, user_id=users[0].user_id, created_at=_FUTURE),
                    ForumLike(post_id=101, user_id=users[1].user_id, created_at=_FUTURE),
                    ForumLike(post_id=100, user_id=users[1].user_id, created_at=_FUTURE),
                ]
            )
    finally:
        engine.dispose()


def _free_port() -> int:
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return int(probe.getsockname()[1])
    except PermissionError:
        raise VerificationFailure("沙箱不允许本机套接字绑定") from None


@contextmanager
def _running_service(settings: Settings, log: TextIO) -> Iterator[httpx.Client]:
    port = _free_port()
    environment = {
        key: value for key, value in os.environ.items() if not key.upper().startswith("JOYFIT_")
    }
    environment.update(
        {
            "PYTHONPATH": str(BACKEND_ROOT),
            "JOYFIT_JWT_SECRET": settings.jwt_secret.get_secret_value(),
            "JOYFIT_RUNTIME_DIR": str(settings.runtime_dir),
            "JOYFIT_LOG_LEVEL": "ERROR",
        }
    )
    child_code = (
        "from app.core.config import Settings; Settings.model_config['env_file'] = None; "
        "import uvicorn; "
        "uvicorn.run('app.main:create_app', factory=True, host='127.0.0.1', "
        f"port={port}, log_level='error', access_log=False)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", child_code],
        cwd=BACKEND_ROOT,
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False
        ) as client:
            deadline = time.monotonic() + 20
            while True:
                _require(process.poll() is None, "真实服务启动")
                try:
                    live, ready = client.get("/api/health/live"), client.get("/api/health/ready")
                    if live.status_code == ready.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                _require(time.monotonic() < deadline, "真实服务就绪")
                time.sleep(0.05)
            yield client
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _get(client: httpx.Client, path: str, params: dict[str, Any] | None = None) -> Any:
    response = client.get(_BASE + path, params=params)
    data = _json_response(response, 200, "真实公共GET与响应契约")["data"]
    _assert_safe(data)
    return data


def _page(client: httpx.Client, path: str, **params: Any) -> dict[str, Any]:
    data = _get(client, path, params)
    _require(isinstance(data, dict), "统一分页结构")
    _require(set(data) == {"records", "total", "totalPages", "page", "size"}, "统一分页结构")
    expected_pages = (data["total"] + data["size"] - 1) // data["size"]
    _require(data["totalPages"] == expected_pages, "统一分页计量")
    _require(len(data["records"]) <= data["size"], "真实数据库分页")
    return dict(data)


def _expired_token(settings: Settings) -> str:
    now = datetime.now(UTC)
    return str(
        jwt.encode(
            {
                "sub": "1",
                "userId": 1,
                "jti": secrets.token_hex(16),
                "iat": int((now - timedelta(hours=2)).timestamp()),
                "exp": int((now - timedelta(hours=1)).timestamp()),
                "iss": settings.jwt_issuer,
                "aud": settings.jwt_audience,
                "authVersion": 1,
            },
            settings.jwt_secret.get_secret_value(),
            algorithm="HS256",
        )
    )


def _verify_public_operations(client: httpx.Client, settings: Settings) -> None:
    paths = [
        "/slogans",
        "/provinces",
        "/stores",
        "/stores/100",
        "/action-categories",
        "/actions",
        "/actions/100",
        "/course-categories",
        "/courses",
        "/courses/102",
        "/activities",
        "/activities/100",
        "/forum/posts",
        "/forum/posts/101",
        "/forum/posts/101/comments",
        "/forum/posts/101/likes",
    ]
    for path in paths:
        _get(client, path)
        for authorization in ("Bearer " + _expired_token(settings), "Bearer malformed.token"):
            response = client.get(_BASE + path, headers={"Authorization": authorization})
            data = _json_response(response, 200, "公共GET忽略过期及畸形会话")["data"]
            _assert_safe(data)
        _json_response(
            client.get(_BASE + path, params={"unknown": "value"}), 400, "未知查询参数拒绝"
        )


def _verify_pages(client: httpx.Client) -> None:
    paths = [
        "/slogans",
        "/stores",
        "/actions",
        "/courses",
        "/activities",
        "/forum/posts",
        "/forum/posts/101/comments",
        "/forum/posts/101/likes",
    ]
    for path in paths:
        first = _page(client, path, page=1, size=1)
        second = _page(client, path, page=2, size=1)
        _require(first["page"] == 1 and second["page"] == 2, "分页页码与大小")
        _require(first["total"] == second["total"] >= 2, "跨页稳定总量")
        _require(first["records"] != second["records"], "跨页记录不重复")
        huge = _page(client, path, page=10**40, size=1)
        _require(huge["records"] == [] and huge["total"] == first["total"], "超大合法页码为空")
        for query in ("page=1&page=2", "size=1&size=2", "page=0", "size=201"):
            _json_response(client.get(_BASE + path + "?" + query), 400, "重复及非法分页拒绝")


def _verify_content(client: httpx.Client) -> None:
    slogans = _page(client, "/slogans", size=200)["records"]
    _require([row["sloganId"] for row in slogans] == [1, 2], "标语启用筛选与稳定排序")
    for path, key in (("/provinces", "provinceId"), ("/action-categories", "categoryId")):
        records = _get(client, path)
        ids = [row[key] for row in records]
        _require(ids == sorted(ids), "字典数组稳定排序")
    stores = _page(client, "/stores", provinceId=1, storeType=2, size=200)["records"]
    _require(
        any(row["storeId"] == 100 and row["isOperating"] == 0 for row in stores), "停业门店可见"
    )
    store = _get(client, "/stores/100")
    provinces = _get(client, "/provinces")
    province = next(row for row in provinces if row["provinceId"] == 1)
    _require(store["provinceName"] == province["provinceName"], "门店权威省名派生")
    _require(isinstance(store["storeLng"], int | float), "坐标为JSON数值")
    for path, filters in (
        ("/stores", {"provinceId": 999999}),
        ("/actions", {"categoryId": 999999}),
        ("/courses", {"categoryId": 999999}),
    ):
        empty = _page(client, path, **filters)
        _require(empty["records"] == [] and empty["total"] == 0, "合法筛选无匹配为空")
    for keyword in ("%", "_", "\\", "step10%", "machine_%\\", "STEP10%_\\LITERAL"):
        records = _page(client, "/actions", keyword=keyword)["records"]
        _require([row["actionId"] for row in records] == [100], "keyword字面匹配及ASCII大小写")
    filtered = _page(client, "/actions", categoryId=1, actionDifficulty=3, keyword="step10")
    _require([row["actionId"] for row in filtered["records"]] == [100], "动作组合筛选")
    courses = _page(client, "/courses", categoryId=1, courseDifficulty=3)["records"]
    _require([row["courseId"] for row in courses] == [102], "课程组合筛选")
    categories = _get(client, "/course-categories")
    _require(all(row["categoryId"] != 100 for row in categories), "停用课程分类隐藏")
    all_courses = _page(client, "/courses", size=200)["records"]
    _require(not ({100, 101} & {row["courseId"] for row in all_courses}), "课程与分类双启用筛选")
    for path in (
        "/courses/100",
        "/courses/101",
        "/courses/999999",
        "/stores/999999",
        "/actions/999999",
    ):
        _json_response(client.get(_BASE + path), 404, "不存在或隐藏详情404")
    activities = _page(client, "/activities", size=1)["records"]
    _require(
        activities[0]["eventId"] == 100 and activities[0]["status"] == "已取消",
        "活动排序及状态展示",
    )
    detail = _get(client, "/activities/100")
    _require(
        detail["eventDate"] == "2020-01-01" and detail["status"] == "已取消", "往期取消活动如实展示"
    )


def _verify_forum(client: httpx.Client) -> None:
    page = _page(client, "/forum/posts", size=1)
    summary = page["records"][0]
    _require(summary["postId"] == 101 and set(summary) == _POST_SUMMARY_KEYS, "帖子摘要字段与排序")
    _require(summary["excerpt"] == _LONG_CONTENT[:200], "帖子摘要精确200字符")
    _require(summary["authorNickname"] == "合成停用作者", "历史停用作者昵称保留")
    detail = _get(client, "/forum/posts/101")
    _require(detail["content"] == _LONG_CONTENT and "excerpt" not in detail, "帖子详情保留全文")
    comments = [
        _page(client, "/forum/posts/101/comments", size=1, page=index) for index in range(1, 6)
    ]
    _require(all(page["total"] == 5 for page in comments), "隐藏评论不计入公共分页")
    rows = [page["records"][0] for page in comments]
    _require([row["commentId"] for row in rows] == list(range(100, 105)), "五层评论全局稳定可达")
    _require(
        [row["parentId"] for row in rows] == [None, 100, 101, 102, 103], "跨页深层评论父引用保留"
    )
    _require(
        all("children" not in row and "comments" not in row for row in rows), "评论平铺无截断嵌套"
    )
    likes = _page(client, "/forum/posts/101/likes", size=200)["records"]
    _require(len(likes) == 2 and all("authorNickname" in row for row in likes), "点赞有界昵称展示")
    _require(
        [row["likeId"] for row in likes] == sorted(row["likeId"] for row in likes), "点赞按ID升序"
    )
    for post_id in (100, 999999):
        for suffix in ("", "/comments", "/likes"):
            _json_response(
                client.get(f"{_BASE}/forum/posts/{post_id}{suffix}"), 404, "隐藏或缺失父帖统一404"
            )


def _verify_input_boundaries(client: httpx.Client) -> None:
    for path in ("/stores", "/actions", "/courses", "/activities", "/forum/posts"):
        for invalid in ("0", "-1", "1.0", "not-an-id"):
            _json_response(client.get(f"{_BASE}{path}/{invalid}"), 400, "非法路径ID统一400")
    for path, query in (
        ("/stores", "provinceId=0"),
        ("/stores", "storeType=3"),
        ("/actions", "categoryId=0"),
        ("/actions", "actionDifficulty=4"),
        ("/courses", "courseDifficulty=0"),
        ("/actions", "keyword=%20%20"),
        ("/actions", "keyword=" + "x" * 65),
        ("/actions", "keyword=a&keyword=b"),
    ):
        _json_response(client.get(_BASE + path + "?" + query), 400, "非法及重复筛选统一400")
    # 仅验证未提供报名能力，不把没有登录导致的401当成业务成功。
    for path in ("/activities/100/register", "/activities/100/enroll"):
        response = client.post(_BASE + path)
        _require(response.status_code in {404, 405}, "活动没有虚假报名成功接口")


def _verify(settings: Settings, log: TextIO) -> list[str]:
    _prepare_database(settings)
    with _running_service(settings, log) as client:
        _verify_public_operations(client, settings)
        _verify_pages(client)
        _verify_content(client)
        _verify_forum(client)
        _verify_input_boundaries(client)
    return [
        "正式Alembic临时文件库与生产BCrypt合成演示数据",
        "真实Uvicorn与HTTPX匿名16个公共GET",
        "过期及畸形Bearer不阻断公共页面",
        "八类数据库分页与跨页稳定排序及超大page",
        "字典数组排序与未知重复查询拒绝",
        "标语启用及课程分类和课程双启用可见性",
        "停业门店保留及权威省名与JSON数值坐标",
        "动作组合筛选与百分号下划线转义符字面匹配及ASCII大小写",
        "往期取消活动如实展示且无报名成功接口",
        "帖子摘要200字符与完整详情隔离",
        "五层评论跨页父引用及平铺可达",
        "隐藏父帖详情评论点赞404与历史作者昵称保留",
        "路径与查询错误400及公共敏感字段隔离",
        "按Popen句柄停止进程及清理临时文件库",
    ]


def main() -> int:
    report: dict[str, Any] = {
        "step": "10",
        "python": sys.version.split()[0],
        "dependencies": {
            package: version(package)
            for package in (
                "fastapi",
                "pydantic",
                "sqlalchemy",
                "bcrypt",
                "httpx",
                "uvicorn",
                "alembic",
            )
        },
        "database": "isolated Alembic file SQLite",
        "transport": "real local HTTP",
        "browserVerified": False,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step10-service-") as directory:
            scratch = Path(directory).resolve()
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                log_level="ERROR",
            )
            with (
                (scratch / "service.log").open("w+", encoding="utf-8") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                report["checks"] = _verify(settings, log)
        report["result"] = "passed"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except VerificationFailure as error:
        report.update({"result": "failed", "stage": str(error)})
    except Exception:
        report.update({"result": "failed", "stage": "隔离真实公共服务验收出现未预期错误"})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
