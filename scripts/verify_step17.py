"""步骤17隔离真实服务/代理/浏览器验收；凭据仅经stdin传递，输出脱敏摘要。"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import timedelta
from pathlib import Path
from typing import Any, TextIO

import httpx
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session
from verify_step11 import PROJECT_ROOT, _free_port, _require, _running_service

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.models import (
    Action,
    ActivityEvent,
    Course,
    ForumComment,
    ForumPost,
    Province,
    Slogan,
    Store,
    User,
)
from app.models.base import SHANGHAI, utc_now


def _stop(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


@contextmanager
def _running_vite(node: Path, backend_url: str, log: TextIO) -> Iterator[str]:
    port = _free_port()
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(("JOYFIT_", "VITE_"))
    }
    environment.update(
        JOYFIT_FRONTEND_HOST="127.0.0.1",
        JOYFIT_FRONTEND_PORT=str(port),
        JOYFIT_BACKEND_PROXY_TARGET=backend_url,
        VITE_API_BASE_PATH="/api",
    )
    process = subprocess.Popen(
        [str(node), str(PROJECT_ROOT / "frontend/node_modules/vite/bin/vite.js")],
        cwd=PROJECT_ROOT / "frontend",
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 30
        with httpx.Client(base_url=base_url, timeout=2, trust_env=False) as client:
            while True:
                _require(process.poll() is None, "真实Vite启动")
                try:
                    ready = client.get("/api/health/ready")
                    if client.get("/").status_code == ready.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                _require(time.monotonic() < deadline, "真实Vite及代理就绪")
                time.sleep(0.05)
        yield base_url
    finally:
        # 仅关闭本脚本创建的准确句柄，不按名称或端口结束其他项目进程。
        _stop(process)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=shutil.which("node"))
    parser.add_argument("--playwright-module", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    parser.add_argument("--artifacts-dir", type=Path)
    return parser.parse_args()


def _browser_check(node: Path, payload: dict[str, Any], log: TextIO) -> dict[str, Any]:
    process = subprocess.Popen(
        [str(node), str(PROJECT_ROOT / "scripts/verify_step17_browser.mjs")],
        cwd=PROJECT_ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=log,
        text=True,
    )
    try:
        output, _ = process.communicate(json.dumps(payload), timeout=240)
        # 不转发原始stdout、堆栈或日志，避免失败时意外泄露请求/认证数据。
        result: Any = json.loads(output)
        _require(isinstance(result, dict), "浏览器脱敏摘要")
        allowed = {
            "result",
            "stage",
            "pageErrors",
            "checks",
            "screenshots",
            "networkMock",
            "loginMethod",
            "browserVersion",
            "nodeVersion",
        }
        _require(set(result) <= allowed, "浏览器摘要白名单")
        _require(result.get("result") in {"passed", "failed"}, "浏览器摘要状态")
        if result["result"] == "passed":
            _require(process.returncode == 0, "真实浏览器退出状态")
            _require(result.get("pageErrors") == 0, "浏览器页面错误")
        _require(result.get("networkMock") is False, "浏览器真实网络")
        return dict(result)
    finally:
        _stop(process)


def _extend_fixtures(settings: Settings) -> None:
    """仅在本脚本临时正式库补齐真实分页/深层回复，绝不使用运行库。"""
    image_dir = settings.runtime_dir / "uploads/avatar"
    image_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (160, 100), "#ff6b35").save(image_dir / "step17-fixture.png", "PNG")
    engine = create_sqlite_engine(settings.database_path)
    now = utc_now()
    today = now.astimezone(SHANGHAI).date()
    try:
        with Session(engine) as session, session.begin():
            member = session.scalar(select(User).where(User.username == "joyfit_demo_member_a"))
            _require(member is not None, "合成会员夹具")
            assert member is not None
            first_store = session.get(Store, 1)
            _require(first_store is not None, "合成门店夹具")
            assert first_store is not None
            first_store.store_lng = 121.4737
            first_store.store_lat = 31.2304
            first_store.store_image_url = "/uploads/avatar/step17-fixture.png"
            session.add(Province(province_id=100, province_name="合成无店省份"))
            for offset in range(10):
                item_id = 100 + offset
                session.add(
                    Slogan(
                        slogan_id=item_id,
                        slogan_name=f"合成标语{offset + 1}",
                        slogan_content=f"合成分页标语{offset + 1}，按适合自己的节奏训练。",
                        status=1,
                    )
                )
                session.add(
                    Store(
                        store_id=item_id,
                        store_name=f"合成分页门店{offset + 1}",
                        store_type=1 if offset % 2 == 0 else 2,
                        province_id=1,
                        province_name="上海市",
                        city="合成城市",
                        address=f"合成地址{offset + 1}号",
                        store_introduction="合成门店信息，仅用于隔离浏览器验收。",
                        store_image_url="/uploads/avatar/step17-fixture.png",
                        business_hours="08:00—22:00",
                        is_operating=0 if offset == 0 else 1,
                    )
                )
                session.add(
                    Action(
                        action_id=item_id,
                        action_name=f"合成分页动作{offset + 1}",
                        category_id=1,
                        action_difficulty=1 if offset % 2 == 0 else 2,
                        action_image_url="/uploads/avatar/step17-fixture.png",
                        action_steps="热身后按可控节奏练习。",
                        attention_points="不适时停止。",
                        applicable_equipment="合成器材",
                        applicable_store_type=3,
                    )
                )
                session.add(
                    Course(
                        course_id=item_id,
                        course_name=f"合成分页课程{offset + 1}",
                        category_id=1,
                        course_difficulty=1 if offset % 2 == 0 else 2,
                        duration_minutes=60,
                        max_participants=10,
                        schedule_info="仅展示，不含预约。",
                        description="合成课程详情。",
                        status=1,
                    )
                )
                session.add(
                    ActivityEvent(
                        event_id=item_id,
                        title=f"合成分页活动{offset + 1}",
                        event_date=today + timedelta(days=offset + 1),
                        location="合成门店",
                        status="已取消" if offset == 0 else "展示中",
                        description="活动仅供浏览，无报名或收费。",
                        tags="合成,展示",
                        created_at=now - timedelta(minutes=offset),
                        updated_at=now,
                    )
                )
                session.add(
                    ForumPost(
                        post_id=item_id,
                        user_id=member.user_id,
                        title="合成跨页深层回复" if offset == 0 else f"合成分页帖子{offset + 1}",
                        content='<img src=x onerror="window.__step17Unsafe=true"> 合成纯文本正文。',
                        like_count=0,
                        comment_count=12 if offset == 0 else 0,
                        status=1,
                        created_at=now + timedelta(days=1)
                        if offset == 0
                        else now - timedelta(minutes=offset),
                    )
                )
            session.flush()
            for offset in range(12):
                session.add(
                    ForumComment(
                        comment_id=100 + offset,
                        post_id=100,
                        user_id=member.user_id,
                        parent_id=None if offset == 0 else 99 + offset,
                        content=f"合成深层评论{offset + 1}",
                        status=1,
                        created_at=now - timedelta(hours=1) + timedelta(seconds=offset),
                    )
                )
                session.flush()
    finally:
        engine.dispose()


def main() -> int:
    args = _arguments()
    report: dict[str, Any] = {
        "step": "17",
        "transport": "real Uvicorn, Vite proxy and Playwright Chromium",
        "result": "failed",
        "networkMock": False,
        "loginFormVerified": False,
        "registerFormVerified": False,
    }
    stage = "准备隔离环境"
    artifacts: Path | None = None
    try:
        _require(isinstance(args.node, str), "可用Node路径")
        node = Path(args.node).expanduser().resolve(strict=True)
        module: Path | None = args.playwright_module
        if module is None:
            # 可使用项目依赖，或由兼容Node运行时相对定位同包的Playwright。
            module = next(
                (
                    candidate
                    for candidate in (
                        PROJECT_ROOT / "frontend/node_modules/playwright/index.mjs",
                        node.parent.parent / "node_modules/playwright/index.mjs",
                        node.parent.parent.parent / "node_modules/playwright/index.mjs",
                    )
                    if candidate.is_file()
                ),
                None,
            )
        if module is not None:
            _require(module.is_absolute() and module.is_file(), "Playwright模块路径")
        if args.browser_executable is not None:
            _require(
                args.browser_executable.is_absolute() and args.browser_executable.is_file(),
                "浏览器路径",
            )
        with tempfile.TemporaryDirectory(prefix="joyfit-step17-") as directory:
            scratch = Path(directory)
            artifacts = (args.artifacts_dir or scratch / "browser-artifacts").expanduser().resolve()
            artifacts.mkdir(parents=True, exist_ok=True)
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                log_level="ERROR",
            )
            password = secrets.token_urlsafe(24)
            with (
                (scratch / "private-service.log").open("w+", encoding="utf-8") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                migrate_database(settings.database_path)
                init_demo(settings.database_path, password)
                _extend_fixtures(settings)
                stage = "真实服务与Vite代理启动"
                with (
                    _running_service(settings, log) as client,
                    _running_vite(node, str(client.base_url).rstrip("/"), log) as base_url,
                ):
                    stage = "真实浏览器路由与会话验收"
                    result = _browser_check(
                        node,
                        {
                            "baseUrl": base_url,
                            "password": password,
                            "registration": {
                                "username": "step17_register_" + secrets.token_hex(6),
                                "phone": "180" + str(secrets.randbelow(100_000_000)).zfill(8),
                            },
                            "accounts": {
                                "1": "joyfit_demo_admin",
                                "2": "joyfit_demo_manager_a",
                                "3": "joyfit_demo_member_a",
                                "4": "joyfit_demo_coach_a",
                            },
                            "playwrightModule": str(module) if module else None,
                            "browserExecutable": str(args.browser_executable)
                            if args.browser_executable
                            else None,
                            "artifactsDir": str(artifacts),
                        },
                        log,
                    )
                report["browser"] = result
                _require(result.get("result") == "passed", "真实浏览器验收")
                report.update(
                    result="passed",
                    artifactsPersisted=args.artifacts_dir is not None,
                    loginFormVerified=True,
                    registerFormVerified=True,
                )
    except Exception:
        report.update(result="failed", stage=stage)
    if args.artifacts_dir is not None and artifacts is not None:
        try:
            (artifacts / "step17-browser-summary.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except OSError:
            report.update(result="failed", stage="保存脱敏验收摘要")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
