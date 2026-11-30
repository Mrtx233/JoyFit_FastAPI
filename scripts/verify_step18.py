"""步骤18真实会员/教练浏览器验收；隔离正式库、随机凭据及脱敏输出。"""

from __future__ import annotations

import argparse
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, TextIO

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session
from verify_step11 import PROJECT_ROOT, _require, _running_service
from verify_step17 import _running_vite, _stop

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.models import (
    Action,
    ActionFavorite,
    Course,
    CourseFavorite,
    StoreCourseSchedule,
    User,
)
from app.models.base import SHANGHAI, utc_now


def _extend_fixtures(settings: Settings) -> dict[str, int]:
    """只修改当前临时数据库，补齐收藏末页和有效七天课表的真实分页。"""
    engine = create_sqlite_engine(settings.database_path)
    now = utc_now()
    today = now.astimezone(SHANGHAI).date()
    try:
        with Session(engine) as session, session.begin():
            member = session.scalar(select(User).where(User.username == "joyfit_demo_member_a"))
            _require(member is not None, "合成会员夹具")
            assert member is not None
            for offset in range(10):
                item_id = 100 + offset
                session.add(
                    Action(
                        action_id=item_id,
                        action_name=f"合成收藏动作{offset + 1}",
                        category_id=1,
                        action_difficulty=1,
                        action_steps="用于隔离验收的合成动作。",
                        applicable_store_type=3,
                    )
                )
                session.add(
                    Course(
                        course_id=item_id,
                        course_name=f"合成收藏课程{offset + 1}",
                        category_id=1,
                        course_difficulty=1,
                        duration_minutes=60,
                        max_participants=10,
                        description="用于隔离验收的合成课程。",
                        status=1,
                    )
                )
            session.flush()
            for offset in range(10):
                session.add(
                    ActionFavorite(
                        user_id=member.user_id,
                        action_id=100 + offset,
                        created_at=now + timedelta(seconds=offset + 1),
                    )
                )
                session.add(
                    CourseFavorite(
                        user_id=member.user_id,
                        course_id=100 + offset,
                        created_at=now + timedelta(seconds=offset + 1),
                    )
                )
            # 六个未来日每天五个合法时段；不同于演示教练/教室，避免冲突。
            for day in range(1, 7):
                for hour in (8, 10, 14, 16, 20):
                    start = datetime.combine(today + timedelta(days=day), time(hour), SHANGHAI)
                    session.add(
                        StoreCourseSchedule(
                            store_id=1,
                            course_id=100,
                            coach_id=None,
                            course_date=start.date(),
                            start_time=start,
                            end_time=start + timedelta(minutes=60),
                            duration_minutes=60,
                            classroom_name="合成验收教室",
                            status=1,
                            created_at=now,
                            updated_at=now,
                        )
                    )
            session.flush()
            return {"favoriteTotalPerKind": 11, "schedulesInSevenDays": 36}
    finally:
        engine.dispose()


def _browser_check(node: Path, payload: dict[str, Any], log: TextIO) -> dict[str, Any]:
    process = subprocess.Popen(
        [str(node), str(PROJECT_ROOT / "scripts/verify_step18_browser.mjs")],
        cwd=PROJECT_ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=log,
        text=True,
    )
    try:
        output, _ = process.communicate(json.dumps(payload), timeout=240)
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
        _require(result.get("networkMock") is False, "浏览器真实网络")
        if result["result"] == "passed":
            _require(process.returncode == 0 and result.get("pageErrors") == 0, "浏览器完成")
        return dict(result)
    finally:
        _stop(process)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=shutil.which("node"))
    parser.add_argument("--playwright-module", type=Path)
    parser.add_argument("--browser-executable", type=Path)
    parser.add_argument("--artifacts-dir", type=Path)
    args = parser.parse_args()
    report: dict[str, Any] = {
        "step": "18",
        "transport": "real Alembic SQLite, Uvicorn, Vite proxy and Playwright Chromium",
        "result": "failed",
        "networkMock": False,
    }
    stage = "准备隔离环境"
    artifacts: Path | None = None
    try:
        _require(isinstance(args.node, str), "可用Node路径")
        node = Path(args.node).expanduser().resolve(strict=True)
        module: Path | None = args.playwright_module
        if module is None:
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
        with tempfile.TemporaryDirectory(prefix="joyfit-step18-") as directory:
            scratch = Path(directory)
            artifacts = (args.artifacts_dir or scratch / "browser-artifacts").expanduser().resolve()
            artifacts.mkdir(parents=True, exist_ok=True)
            upload = scratch / "synthetic-avatar.png"
            Image.new("RGB", (128, 128), "#ff6b35").save(upload, "PNG")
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
                report["fixtures"] = _extend_fixtures(settings)
                stage = "真实服务与Vite代理启动"
                with (
                    _running_service(settings, log) as client,
                    _running_vite(node, str(client.base_url).rstrip("/"), log) as base_url,
                ):
                    stage = "真实浏览器会员教练验收"
                    result = _browser_check(
                        node,
                        {
                            "baseUrl": base_url,
                            "password": password,
                            "nextPassword": secrets.token_urlsafe(24),
                            "nextUsername": "step18_member_" + secrets.token_hex(6),
                            "member": "joyfit_demo_member_a",
                            "coach": "joyfit_demo_coach_a",
                            "uploadPath": str(upload),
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
                report.update(result="passed", artifactsPersisted=args.artifacts_dir is not None)
    except Exception:
        report.update(result="failed", stage=stage)
    if args.artifacts_dir is not None and artifacts is not None:
        try:
            (artifacts / "step18-browser-summary.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError:
            report.update(result="failed", stage="保存脱敏验收摘要")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
