"""步骤14真实排课与会员课表、冲突和进程重启验收。"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from verify_step11 import _body, _headers, _login, _require, _running_service

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.migrations import migrate_database
from app.models.base import SHANGHAI


def main() -> int:
    report: dict[str, Any] = {
        "step": "14",
        "transport": "real Uvicorn HTTP and full restart",
        "browserVerified": False,
    }
    stage = "准备隔离环境"
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step14-") as directory:
            scratch = Path(directory)
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                log_level="ERROR",
            )
            password = secrets.token_urlsafe(24)
            day = (datetime.now(SHANGHAI).date() + timedelta(days=30)).isoformat()
            dates = {"fromDate": day, "toDate": day}
            base = "/api/manager/store-course-schedules"
            with (
                (scratch / "service.log").open("w+", encoding="utf-8") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                migrate_database(settings.database_path)
                init_demo(settings.database_path, password)
                with _running_service(settings, log) as client:
                    manager, _ = _login(client, "joyfit_demo_manager_a", password)
                    other, _ = _login(client, "joyfit_demo_manager_b", password)
                    member, _ = _login(client, "joyfit_demo_member_a", password)
                    _, coach_id = _login(client, "joyfit_demo_coach_a", password)
                    headers = _headers(manager)
                    stage = "读取本店课表"
                    _body(client.get(base), 401, stage)
                    _body(client.get(base, headers=_headers(member)), 403, stage)
                    _require(
                        _body(client.get(base, headers=headers, params=dates), 200, stage)["data"][
                            "total"
                        ]
                        == 0,
                        stage,
                    )
                    course = _body(client.get("/api/index/courses"), 200, stage)["data"]["records"][
                        0
                    ]
                    duration = course["durationMinutes"] or 120
                    payload = {
                        "courseId": course["courseId"],
                        "coachId": coach_id,
                        "courseDate": day,
                        "startTime": f"{day}T08:00:00+08:00",
                        "classroomName": "合成排课教室",
                    }
                    stage = "新增有效时长快照"
                    created = _body(client.post(base, headers=headers, json=payload), 200, stage)[
                        "data"
                    ]
                    sid = created["scheduleId"]
                    _require(
                        created["durationMinutes"] == duration
                        and datetime.fromisoformat(created["endTime"])
                        - datetime.fromisoformat(created["startTime"])
                        == timedelta(minutes=duration),
                        stage,
                    )
                    stage = "冲突与归属"
                    _body(client.post(base, headers=headers, json=payload), 409, stage)
                    _body(client.get(f"{base}/{sid}", headers=_headers(other)), 403, stage)
                    _body(
                        client.patch(
                            f"{base}/{sid}", headers=headers, json={"endTime": created["endTime"]}
                        ),
                        400,
                        stage,
                    )
                    _body(
                        client.patch(
                            f"{base}/{sid}",
                            headers=headers,
                            json={
                                "courseDate": (
                                    datetime.fromisoformat(day).date() + timedelta(days=1)
                                ).isoformat()
                            },
                        ),
                        400,
                        stage,
                    )
                    stage = "取消与会员读取"
                    cancelled = _body(
                        client.patch(
                            f"{base}/{sid}",
                            headers=headers,
                            json={"status": 0, "coachId": None, "classroomName": None},
                        ),
                        200,
                        stage,
                    )["data"]
                    _require(
                        cancelled["coachId"] is None and cancelled["classroomName"] is None, stage
                    )
                    _require(
                        _body(
                            client.get(
                                "/api/me/store-course-schedules",
                                headers=_headers(member),
                                params=dates,
                            ),
                            200,
                            stage,
                        )["data"]["total"]
                        == 0,
                        stage,
                    )
                    replacement = _body(
                        client.post(base, headers=headers, json=payload), 200, stage
                    )["data"]
                    active_id = replacement["scheduleId"]
                    _body(
                        client.patch(f"{base}/{sid}", headers=headers, json={"status": 1}),
                        409,
                        stage,
                    )
                    page = _body(
                        client.get(
                            "/api/me/store-course-schedules", headers=_headers(member), params=dates
                        ),
                        200,
                        stage,
                    )["data"]
                    _require(
                        page["total"] == 1 and page["records"][0]["scheduleId"] == active_id, stage
                    )
                stage = "完整服务重启持久性"
                with _running_service(settings, log) as client:
                    page = _body(client.get(base, headers=headers, params=dates), 200, stage)[
                        "data"
                    ]
                    _require(
                        page["total"] == 2 and {row["status"] for row in page["records"]} == {0, 1},
                        stage,
                    )
                    _body(client.delete(f"{base}/{active_id}", headers=headers), 200, stage)
                    _body(client.delete(f"{base}/{sid}", headers=headers), 200, stage)
                    _body(client.get(f"{base}/{sid}", headers=headers), 404, stage)
                    _require(
                        _body(
                            client.get(
                                "/api/me/store-course-schedules",
                                headers=_headers(member),
                                params=dates,
                            ),
                            200,
                            stage,
                        )["data"]["total"]
                        == 0,
                        stage,
                    )
        report.update(
            result="passed",
            checks=[
                "Formal Alembic file SQLite and random cost12 credentials",
                "Six schedule operations, strict role/current-store boundaries",
                "Server duration/end snapshots, strict date and read-only fields",
                "Conflict409, cancelled slots reusable and reactivation protected",
                "Member only active schedules, full process restart and actual delete",
            ],
        )
    except Exception:
        report.update(result="failed", stage=stage)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
