"""步骤19真实店长工作台验收；正式临时库、随机凭据和脱敏报告。"""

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
from app.models import Course, StoreCourseSchedule, User, UserProfile, UserStore
from app.models.base import SHANGHAI, utc_now


def _extend_fixtures(settings: Settings) -> dict[str, Any]:
    """只补充本脚本正式迁移的临时库，覆盖分页、停用及最新归属。"""
    engine = create_sqlite_engine(settings.database_path)
    now = utc_now()
    today = now.astimezone(SHANGHAI).date()
    try:
        with Session(engine) as session, session.begin():
            manager = session.scalar(select(User).where(User.username == "joyfit_demo_manager_a"))
            _require(manager is not None, "合成店长夹具")
            assert manager is not None
            for offset in range(14):
                user_id = 100 + offset
                role_id = 4 if offset == 11 else 3
                session.add(
                    User(
                        user_id=user_id,
                        username=f"step19_synthetic_person_{offset + 1}",
                        role_id=role_id,
                        real_name=f"合成分页人员{offset + 1}",
                        phone=None,
                        password=manager.password,
                        status=0 if offset in (10, 11) else 1,
                        auth_version=1,
                    )
                )
                session.flush()
                session.add(UserProfile(user_id=user_id, level=1 if role_id == 3 else None))
                session.add(UserStore(user_id=user_id, role_id=role_id, store_id=1, created_at=now))
                session.flush()
                if offset in (12, 13):
                    # 最新关联转他店/解绑；历史本店关联不得使人员泄露。
                    session.add(
                        UserStore(
                            user_id=user_id,
                            role_id=role_id,
                            store_id=2 if offset == 12 else None,
                            created_at=now,
                        )
                    )
            session.add(
                Course(
                    course_id=100,
                    course_name="合成店长分页课程",
                    category_id=1,
                    course_difficulty=1,
                    duration_minutes=60,
                    max_participants=10,
                    description="独立临时库浏览器验收课程。",
                    status=1,
                )
            )
            session.flush()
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
                            classroom_name="合成分页教室",
                            status=1,
                            created_at=now,
                            updated_at=now,
                        )
                    )
            session.flush()
            other_schedule = session.scalar(
                select(StoreCourseSchedule.schedule_id)
                .where(StoreCourseSchedule.store_id == 2)
                .order_by(StoreCourseSchedule.schedule_id)
            )
            _require(other_schedule is not None, "他店合成排期")
            return {
                "activePeople": {"total": 12, "members": 11, "coaches": 1},
                "allPeople": {"total": 14, "members": 12, "coaches": 2},
                "inactivePeople": {"total": 2, "members": 1, "coaches": 1},
                "schedulesInSevenDays": 36,
                "memberId": 4,
                "coachId": 6,
                "otherMemberId": 5,
                "otherScheduleId": other_schedule,
                "excludedPeopleIds": [5, 7, 112, 113],
                "scheduleDate": (today + timedelta(days=2)).isoformat(),
                "joinTime": datetime.combine(today, time(9), SHANGHAI).isoformat(),
                "expireDate": (today + timedelta(days=400)).isoformat(),
            }
    finally:
        engine.dispose()


def _browser_check(node: Path, payload: dict[str, Any], log: TextIO) -> dict[str, Any]:
    process = subprocess.Popen(
        [str(node), str(PROJECT_ROOT / "scripts/verify_step19_browser.mjs")],
        cwd=PROJECT_ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=log,
        text=True,
    )
    try:
        output, _ = process.communicate(json.dumps(payload), timeout=300)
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
        "step": "19",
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
        with tempfile.TemporaryDirectory(prefix="joyfit-step19-") as directory:
            scratch = Path(directory)
            artifacts = (args.artifacts_dir or scratch / "browser-artifacts").expanduser().resolve()
            artifacts.mkdir(parents=True, exist_ok=True)
            upload = scratch / "synthetic-store.png"
            Image.new("RGB", (160, 100), "#ff6b35").save(upload, "PNG")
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
                fixtures = _extend_fixtures(settings)
                report["fixtures"] = {
                    key: fixtures[key]
                    for key in (
                        "activePeople",
                        "allPeople",
                        "inactivePeople",
                        "schedulesInSevenDays",
                    )
                }
                stage = "真实服务与Vite代理启动"
                with (
                    _running_service(settings, log) as client,
                    _running_vite(node, str(client.base_url).rstrip("/"), log) as base_url,
                ):
                    stage = "真实浏览器店长验收"
                    result = _browser_check(
                        node,
                        {
                            "baseUrl": base_url,
                            "password": password,
                            "nextPassword": secrets.token_urlsafe(24),
                            "nextPhone": "139"
                            + "".join(str(secrets.randbelow(10)) for _ in range(8)),
                            "manager": "joyfit_demo_manager_a",
                            "fixtures": fixtures,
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
            (artifacts / "step19-browser-summary.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except OSError:
            report.update(result="failed", stage="保存脱敏验收摘要")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
