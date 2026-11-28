"""步骤11真实收藏HTTP与完整进程重启验收；只输出脱敏结果。"""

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
from importlib.metadata import version
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

import httpx  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.data_setup.demo import init_demo  # noqa: E402
from app.db.engine import create_sqlite_engine  # noqa: E402
from app.db.migrations import migrate_database  # noqa: E402
from app.models import Action, Course, CourseCategory, Permission, RolePermission  # noqa: E402

_BASE = "/api/me"
_ACCOUNT_NAMES = (
    "joyfit_demo_admin",
    "joyfit_demo_manager_a",
    "joyfit_demo_member_a",
    "joyfit_demo_coach_a",
    "joyfit_demo_member_b",
)
_PRIVATE_FIELDS = {
    "password",
    "usernameKey",
    "authVersion",
    "token",
    "phone",
    "profile",
    "permissions",
    "realName",
}


class VerificationFailure(Exception):
    """固定验收阶段名，不携带凭据、响应或底层错误。"""


def _require(condition: bool, stage: str) -> None:
    if not condition:
        raise VerificationFailure(stage)


def _body(response: httpx.Response, status: int, stage: str) -> dict[str, Any]:
    _require(response.status_code == status, stage)
    body: dict[str, Any] = response.json()
    _require(set(body) == {"code", "message", "data", "timestamp"}, stage)
    _require(body["code"] == status and body["timestamp"].endswith("Z"), stage)
    return body


def _safe(value: Any) -> None:
    if isinstance(value, dict):
        _require(not (_PRIVATE_FIELDS & value.keys()), "收藏字段安全白名单")
        for child in value.values():
            _safe(child)
    elif isinstance(value, list):
        for child in value:
            _safe(child)


def _prepare_database(settings: Settings, password: str) -> None:
    migrate_database(settings.database_path)
    init_demo(settings.database_path, password)
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            session.add_all(
                [
                    Action(action_id=100, action_name="合成收藏动作一", category_id=1),
                    Action(action_id=101, action_name="合成收藏动作二", category_id=1),
                    CourseCategory(category_id=100, category_name="合成启用分类", status=1),
                    CourseCategory(category_id=101, category_name="合成停用分类", status=0),
                ]
            )
            session.flush()
            session.add_all(
                [
                    Course(
                        course_id=100,
                        course_name="合成可收藏课程",
                        category_id=100,
                        status=1,
                    ),
                    Course(
                        course_id=101,
                        course_name="合成分类停用课程",
                        category_id=101,
                        status=1,
                    ),
                    Course(
                        course_id=102,
                        course_name="合成停用课程",
                        category_id=100,
                        status=0,
                    ),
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
                    live, ready = (
                        client.get("/api/health/live"),
                        client.get("/api/health/ready"),
                    )
                    if live.status_code == ready.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                _require(time.monotonic() < deadline, "真实服务就绪")
                time.sleep(0.05)
            yield client
    finally:
        # 只使用本脚本创建的准确Popen句柄，不按进程名称或端口结束服务。
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def _login(client: httpx.Client, username: str, password: str) -> tuple[str, int]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    data = _body(response, 200, "生产BCrypt合成凭据登录")["data"]
    _require(isinstance(data["token"], str), "生产BCrypt合成凭据登录")
    return str(data["token"]), int(data["user"]["userId"])


def _request(
    client: httpx.Client,
    token: str,
    method: str,
    path: str,
    *,
    status: int = 200,
    params: dict[str, Any] | None = None,
    content: bytes | None = None,
) -> Any:
    response = client.request(
        method, _BASE + path, headers=_headers(token), params=params, content=content
    )
    data = _body(response, status, "收藏真实HTTP响应与状态码")["data"]
    _safe(data)
    return data


def _state(
    client: httpx.Client,
    token: str,
    kind: str,
    method: str,
    target: int,
    *,
    status: int = 200,
) -> None:
    data = _request(client, token, method, f"/{kind}-favorites/{target}", status=status)
    if status == 200:
        _require(
            data == {f"{kind}Id": target, "favorited": method == "PUT"},
            "明确期望收藏状态及幂等响应",
        )


def _page(client: httpx.Client, token: str, kind: str, **params: Any) -> dict[str, Any]:
    data = _request(client, token, "GET", f"/{kind}-favorites", params=params)
    _require(isinstance(data, dict), "真实分页结构")
    _require(set(data) == {"records", "total", "totalPages", "page", "size"}, "真实分页结构")
    _require(
        data["totalPages"] == (data["total"] + data["size"] - 1) // data["size"],
        "分页计量",
    )
    _require(len(data["records"]) <= data["size"], "分页记录有界")
    return dict(data)


def _statuses(
    client: httpx.Client, token: str, kind: str, ids: list[int], expected: list[bool]
) -> None:
    data = _request(
        client,
        token,
        "GET",
        f"/{kind}-favorites/status",
        params={"ids": ",".join(map(str, ids))},
    )
    _require(
        data
        == {
            "records": [
                {f"{kind}Id": item, "favorited": flag}
                for item, flag in zip(ids, expected, strict=True)
            ]
        },
        "本人有界状态保留请求顺序及未知false",
    )


def _role_grants(settings: Settings, codes: tuple[str, ...], *, enabled: bool) -> None:
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            permission_ids = list(
                session.scalars(select(Permission.id).where(Permission.permission_code.in_(codes)))
            )
            _require(len(permission_ids) == len(codes), "合成精确权限目录")
            if enabled:
                session.add_all(
                    RolePermission(role_id=3, permission_id=item) for item in permission_ids
                )
            else:
                session.execute(
                    delete(RolePermission).where(
                        RolePermission.role_id == 3,
                        RolePermission.permission_id.in_(permission_ids),
                    )
                )
    finally:
        engine.dispose()


def _verify_input(client: httpx.Client, token: str) -> None:
    for kind in ("action", "course"):
        base = f"/{kind}-favorites"
        for method, path in (
            ("GET", base),
            ("GET", base + "/status?ids=100"),
            ("PUT", base + "/100"),
            ("DELETE", base + "/100"),
        ):
            _body(client.request(method, _BASE + path), 401, "匿名收藏八操作拒绝")
            _body(
                client.request(method, _BASE + path, headers=_headers("invalid.synthetic")),
                401,
                "无效会话拒绝",
            )
        for suffix, params in (
            ("", {"userId": 1}),
            ("", {"page": 0}),
            ("", {"size": 201}),
            ("/status", {"ids": "100,100"}),
            ("/status", {"ids": "0"}),
            ("/status", {"ids": "9223372036854775808"}),
            ("/status", {"ids": "1.0"}),
            ("/status", {"ids": ",".join(map(str, range(1000, 1201)))}),
        ):
            _request(client, token, "GET", base + suffix, params=params, status=400)
        _request(client, token, "GET", base + "/status", status=400)
        _request(client, token, "GET", base + "/status?ids=100&ids=101", status=400)
        _request(client, token, "GET", base + "?page=1&page=2", status=400)
        _statuses(client, token, kind, list(range(1000, 1200)), [False] * 200)
        for identifier in ("0", "-1", "1.0", "true", "9223372036854775808"):
            for method in ("PUT", "DELETE"):
                _request(client, token, method, base + "/" + identifier, status=400)
        for method in ("PUT", "DELETE"):
            _request(
                client,
                token,
                method,
                base + "/100",
                content=b'{"userId":1}',
                status=400,
            )
            _request(client, token, method, base + "/100?userId=1", status=400)
        _state(client, token, kind, "PUT", 999999, status=404)
        _state(client, token, kind, "DELETE", 999999)


def _verify_default_roles(
    client: httpx.Client, accounts: list[tuple[str, int]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    admin_action: dict[str, Any] = {}
    admin_course: dict[str, Any] = {}
    for token, user_id in accounts[:4]:
        for kind in ("action", "course"):
            _state(client, token, kind, "PUT", 100)
            first = _page(client, token, kind, size=200)
            saved = next(row for row in first["records"] if row[f"{kind}Id"] == 100)
            _require(
                saved["userId"] == user_id and saved[kind][f"{kind}Id"] == 100,
                "四角色可信本人归属",
            )
            _state(client, token, kind, "PUT", 100)
            _require(
                _page(client, token, kind, size=200) == first,
                "重复PUT不改关系ID时间及总量",
            )
            _statuses(client, token, kind, [999999, 100], [False, True])
            if token == accounts[0][0]:
                if kind == "action":
                    admin_action = saved
                else:
                    admin_course = saved
    member_token, member_id = accounts[2]
    other_token, _ = accounts[4]
    _state(client, other_token, "action", "PUT", 101)
    _statuses(client, member_token, "action", [101], [False])
    _state(client, member_token, "action", "DELETE", 101)
    _statuses(client, other_token, "action", [101], [True])
    _state(client, member_token, "action", "PUT", 101)
    first = _page(client, member_token, "action", page=1, size=1)
    second = _page(client, member_token, "action", page=2, size=1)
    _require(first["total"] == second["total"] >= 2, "本人收藏跨页总量稳定")
    _require(
        first["records"][0]["favoriteId"] > second["records"][0]["favoriteId"],
        "收藏按favoriteId倒序",
    )
    _require(
        all(row["userId"] == member_id for row in first["records"] + second["records"]),
        "列表只含本人关系",
    )
    huge = _page(client, member_token, "action", page=10**40, size=1)
    _require(
        huge["records"] == [] and huge["total"] == first["total"],
        "超大合法页码安全空页",
    )
    _state(client, member_token, "action", "DELETE", 101)
    _state(client, member_token, "action", "DELETE", 101)
    _statuses(client, member_token, "action", [101], [False])
    return admin_action, admin_course


def _verify_permissions(client: httpx.Client, token: str, settings: Settings) -> None:
    read_codes = ("profile:all", "member:select")
    _role_grants(settings, read_codes, enabled=False)
    try:
        for kind in ("action", "course"):
            _request(client, token, "GET", f"/{kind}-favorites", status=403)
            _request(
                client,
                token,
                "GET",
                f"/{kind}-favorites/status",
                params={"ids": "100"},
                status=403,
            )
            _state(client, token, kind, "DELETE", 100)
            _state(client, token, kind, "PUT", 100)
    finally:
        _role_grants(settings, read_codes, enabled=True)
    _role_grants(settings, ("profile:favorite:write",), enabled=False)
    try:
        for kind in ("action", "course"):
            _page(client, token, kind)
            _statuses(client, token, kind, [100], [True])
            _state(client, token, kind, "PUT", 100, status=403)
            _state(client, token, kind, "DELETE", 100, status=403)
    finally:
        _role_grants(settings, ("profile:favorite:write",), enabled=True)


def _verify_disabled_courses(client: httpx.Client, token: str, settings: Settings) -> None:
    _state(client, token, "course", "PUT", 101, status=409)
    _state(client, token, "course", "PUT", 102, status=409)
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            course = session.get(Course, 100)
            _require(course is not None, "合成课程存在")
            assert course is not None
            course.status = 0
    finally:
        engine.dispose()
    historical = _page(client, token, "course", size=200)
    saved = next(row for row in historical["records"] if row["courseId"] == 100)
    _require(saved["course"]["status"] == 0, "停用课程收藏历史保留真实状态")
    _statuses(client, token, "course", [100], [True])
    _state(client, token, "course", "PUT", 100, status=409)
    _state(client, token, "course", "DELETE", 100)
    _state(client, token, "course", "DELETE", 100)
    _statuses(client, token, "course", [100], [False])


def _verify(settings: Settings, log: TextIO) -> list[str]:
    password = secrets.token_urlsafe(24)
    _prepare_database(settings, password)
    with _running_service(settings, log) as client:
        accounts = [_login(client, username, password) for username in _ACCOUNT_NAMES]
        _verify_input(client, accounts[0][0])
        admin_action, admin_course = _verify_default_roles(client, accounts)
        _verify_permissions(client, accounts[2][0], settings)
        _verify_disabled_courses(client, accounts[2][0], settings)
    # 前一Popen已完整退出；重建真实服务后继续使用先前会话验证持久关系。
    with _running_service(settings, log) as client:
        token = accounts[0][0]
        for kind, expected in (("action", admin_action), ("course", admin_course)):
            saved = next(
                row
                for row in _page(client, token, kind, size=200)["records"]
                if row[f"{kind}Id"] == 100
            )
            _require(
                saved["favoriteId"] == expected["favoriteId"]
                and saved["createdAt"] == expected["createdAt"],
                "真实重启保留收藏ID及UTC时间",
            )
            _statuses(client, token, kind, [100], [True])
            _state(client, token, kind, "DELETE", 100)
            _state(client, token, kind, "DELETE", 100)
            _statuses(client, token, kind, [100], [False])
            _statuses(client, accounts[1][0], kind, [100], [True])
    return [
        "正式Alembic临时SQLite与随机合成凭据及生产BCrypt cost12",
        "四角色默认权限访问8个本人收藏操作",
        "匿名及非法会话401与功能权限403区分",
        "重复PUT不改关系ID/UTC时间，重复DELETE明确false",
        "列表关系与安全目标合并、favoriteId倒序真实分页及超大空页",
        "本人隔离和他人收藏不受本人删除影响",
        "状态1至200个有界ID按请求顺序，未知false及非法重复400",
        "目标不存在404，课程或分类停用409，历史保留且允许取消",
        "数据库即时撤权及读写独立权限",
        "完整停止后重启真实Uvicorn保留收藏ID/时间及本人隔离",
        "只清理自身Popen进程与独立临时数据，未执行浏览器",
    ]


def main() -> int:
    report: dict[str, Any] = {
        "step": "11",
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
        "transport": "real local HTTP and complete process restart",
        "browserVerified": False,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step11-service-") as directory:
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
        report.update({"result": "failed", "stage": "隔离真实收藏服务验收出现未预期错误"})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
