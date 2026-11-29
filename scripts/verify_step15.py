"""步骤15管理员真实HTTP、未来排期及完整进程重启验收；输出脱敏摘要。"""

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


def _safe(value: Any) -> None:
    if isinstance(value, dict):
        _require(not {"password", "usernameKey", "authVersion", "token"} & value.keys(), "安全输出")
        for child in value.values():
            _safe(child)
    elif isinstance(value, list):
        for child in value:
            _safe(child)


def main() -> int:
    report: dict[str, Any] = {"step": "15", "transport": "real Uvicorn HTTP and full restart"}
    stage = "准备隔离环境"
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step15-") as directory:
            scratch = Path(directory)
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                log_level="ERROR",
            )
            password = secrets.token_urlsafe(24)
            day = (datetime.now(SHANGHAI).date() + timedelta(days=30)).isoformat()
            with (
                (scratch / "service.log").open("w+", encoding="utf-8") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                migrate_database(settings.database_path)
                init_demo(settings.database_path, password)
                with _running_service(settings, log) as client:
                    admin, admin_id = _login(client, "joyfit_demo_admin", password)
                    manager, _ = _login(client, "joyfit_demo_manager_a", password)
                    headers = _headers(admin)

                    def call(method: str, path: str, payload: Any = None, status: int = 200) -> Any:
                        response = client.request(method, path, headers=headers, json=payload)
                        result = _body(response, status, stage)["data"]
                        _safe(result)
                        return result

                    stage = "角色、分页及真实统计"
                    _body(client.get("/api/admin/users"), 401, stage)
                    _body(client.get("/api/admin/users", headers=_headers(manager)), 403, stage)
                    people = call("GET", "/api/admin/users?size=1")
                    _require(len(people["records"]) == 1 and people["total"] == 7, stage)
                    counts = call("GET", "/api/admin/users/role-counts")
                    statistics = call("GET", "/api/admin/statistics")
                    _require(counts["total"] == statistics["userTotal"] == 7, stage)
                    _require(
                        len(counts["records"]) == 4 and len(statistics["resourceCounts"]) == 8,
                        stage,
                    )
                    call("DELETE", f"/api/admin/users/{admin_id}", status=409)
                    call("PATCH", f"/api/admin/users/{admin_id}", {"user": {"roleId": 2}}, 409)

                    stage = "账号与档案原子维护、重复及批改回滚"
                    member = call(
                        "POST",
                        "/api/admin/users",
                        {
                            "user": {
                                "username": "SyntheticLiveMember",
                                "password": password,
                                "roleId": 3,
                            }
                        },
                    )
                    member_id = member["user"]["userId"]
                    _require(
                        member["profile"] is not None and member["currentStore"] is None, stage
                    )
                    call(
                        "POST",
                        "/api/admin/users",
                        {
                            "user": {
                                "username": "syntheticlivemember",
                                "password": password,
                                "roleId": 3,
                            }
                        },
                        409,
                    )
                    call(
                        "PATCH",
                        "/api/admin/users/batch",
                        {
                            "items": [
                                {"userId": member_id, "user": {"realName": "应回滚"}},
                                {"userId": 999999, "user": {"status": 0}},
                            ]
                        },
                        404,
                    )
                    _require(
                        call("GET", f"/api/admin/users/{member_id}")["user"]["realName"] is None,
                        stage,
                    )
                    batch = call(
                        "PATCH",
                        "/api/admin/users/batch",
                        {
                            "items": [
                                {
                                    "userId": member_id,
                                    "user": {"realName": "合成账号"},
                                    "profile": {
                                        "level": 4,
                                        "joinTime": f"{day}T08:00:00+08:00",
                                        "expireDate": day,
                                    },
                                }
                            ]
                        },
                    )
                    _require(batch["updatedCount"] == 1, stage)
                    call(
                        "PATCH",
                        f"/api/admin/users/{member_id}",
                        {"profile": {"joinTime": None, "expireDate": None, "intro": None}},
                    )

                    stage = "八资源真实CRUD与引用保护"
                    slogan = call(
                        "POST",
                        "/api/admin/slogans",
                        {"sloganName": "合成标语", "sloganContent": "真实HTTP验收"},
                    )
                    activity = call(
                        "POST",
                        "/api/admin/activities",
                        {
                            "title": "合成活动",
                            "eventDate": day,
                            "location": "合成地点",
                            "status": "展示中",
                            "description": "无报名操作",
                        },
                    )
                    province = call(
                        "POST",
                        "/api/admin/store-provinces",
                        {"provinceName": "合成省", "centerLng": 120, "centerLat": 30},
                    )
                    pid = province["provinceId"]
                    store = call(
                        "POST",
                        "/api/admin/stores",
                        {"storeName": "合成门店", "storeType": 1, "provinceId": pid},
                    )
                    store_id = store["storeId"]
                    free_store = call(
                        "POST",
                        "/api/admin/stores",
                        {"storeName": "可删除合成门店", "storeType": 2, "provinceId": pid},
                    )
                    call("DELETE", f"/api/admin/stores/{free_store['storeId']}")
                    action_category = call(
                        "POST", "/api/admin/action-categories", {"categoryName": "合成动作分类"}
                    )
                    action = call(
                        "POST",
                        "/api/admin/actions",
                        {"actionName": "合成动作", "categoryId": action_category["categoryId"]},
                    )
                    category = call(
                        "POST", "/api/admin/course-categories", {"categoryName": "合成课程分类"}
                    )
                    category_id = category["categoryId"]
                    course = call(
                        "POST",
                        "/api/admin/courses",
                        {
                            "courseName": "合成排课课程",
                            "categoryId": category_id,
                            "durationMinutes": 120,
                        },
                    )
                    course_id = course["courseId"]
                    adjacent = call(
                        "POST",
                        "/api/admin/courses",
                        {
                            "courseName": "相邻课程",
                            "categoryId": category_id,
                            "durationMinutes": 90,
                        },
                    )
                    resources = [
                        ("slogans", "sloganId", slogan, {"sloganContent": "已更新"}),
                        ("activities", "eventId", activity, {"tags": None}),
                        (
                            "store-provinces",
                            "provinceId",
                            province,
                            {"provinceName": "合成权威省", "centerLng": None, "centerLat": None},
                        ),
                        ("stores", "storeId", store, {"address": None}),
                        (
                            "action-categories",
                            "categoryId",
                            action_category,
                            {"categoryImageUrl": None},
                        ),
                        ("actions", "actionId", action, {"actionSteps": None}),
                        ("course-categories", "categoryId", category, {"description": None}),
                        ("courses", "courseId", course, {"description": None}),
                    ]
                    for resource, key, record, patch in resources:
                        base = f"/api/admin/{resource}"
                        page = call("GET", base + "?size=1")
                        _require(page["total"] >= 1 and len(page["records"]) == 1, stage)
                        call("GET", f"{base}/{record[key]}")
                        call("PATCH", f"{base}/{record[key]}", patch)
                    _require(
                        call("GET", f"/api/admin/stores/{store_id}")["provinceName"]
                        == "合成权威省",
                        stage,
                    )
                    call("DELETE", f"/api/admin/store-provinces/{pid}", status=409)
                    call(
                        "DELETE",
                        f"/api/admin/action-categories/{action_category['categoryId']}",
                        status=409,
                    )
                    call("DELETE", f"/api/admin/course-categories/{category_id}", status=409)
                    call("DELETE", f"/api/admin/actions/{action['actionId']}")
                    call("DELETE", f"/api/admin/action-categories/{action_category['categoryId']}")
                    call("DELETE", f"/api/admin/activities/{activity['eventId']}")
                    call("DELETE", f"/api/admin/slogans/{slogan['sloganId']}")
                    empty_province = call(
                        "POST", "/api/admin/store-provinces", {"provinceName": "可删除省"}
                    )
                    call("DELETE", f"/api/admin/store-provinces/{empty_province['provinceId']}")

                    stage = "门店绑定幂等与未来排期保护"
                    manager_store = _body(
                        client.get("/api/manager/store", headers=_headers(manager)), 200, stage
                    )["data"]["storeId"]
                    coach = call(
                        "POST",
                        "/api/admin/users",
                        {
                            "user": {
                                "username": "SyntheticLiveCoach",
                                "password": password,
                                "roleId": 4,
                            }
                        },
                    )
                    coach_id = coach["user"]["userId"]
                    relation = call(
                        "PUT", f"/api/admin/users/{coach_id}/store", {"storeId": manager_store}
                    )
                    _require(
                        call(
                            "PUT", f"/api/admin/users/{coach_id}/store", {"storeId": manager_store}
                        )
                        == relation,
                        stage,
                    )
                    coach_token, _ = _login(client, "SyntheticLiveCoach", password)
                    schedule_base = "/api/manager/store-course-schedules"
                    payload = {
                        "courseId": course_id,
                        "coachId": coach_id,
                        "courseDate": day,
                        "startTime": f"{day}T08:00:00+08:00",
                        "classroomName": "合成冲突教室",
                    }
                    first = _body(
                        client.post(schedule_base, headers=_headers(manager), json=payload),
                        200,
                        stage,
                    )["data"]
                    second = _body(
                        client.post(
                            schedule_base,
                            headers=_headers(manager),
                            json={
                                **payload,
                                "courseId": adjacent["courseId"],
                                "startTime": f"{day}T10:00:00+08:00",
                            },
                        ),
                        200,
                        stage,
                    )["data"]
                    call("PATCH", f"/api/admin/courses/{course_id}", {"durationMinutes": 180}, 409)
                    _require(
                        call("GET", f"/api/admin/courses/{course_id}")["durationMinutes"] == 120,
                        stage,
                    )
                    call("PATCH", f"/api/admin/courses/{course_id}", {"durationMinutes": 60})
                    _require(
                        _body(
                            client.get(
                                f"{schedule_base}/{first['scheduleId']}", headers=_headers(manager)
                            ),
                            200,
                            stage,
                        )["data"]["durationMinutes"]
                        == 60,
                        stage,
                    )
                    for method, path, patch in [
                        ("PATCH", f"/api/admin/courses/{course_id}", {"status": 0}),
                        ("PATCH", f"/api/admin/course-categories/{category_id}", {"status": 0}),
                        ("PATCH", f"/api/admin/users/{coach_id}", {"user": {"roleId": 3}}),
                        ("DELETE", f"/api/admin/users/{coach_id}", None),
                        ("PUT", f"/api/admin/users/{coach_id}/store", {"storeId": store_id}),
                    ]:
                        call(method, path, patch, 409)
                    for sid in (first["scheduleId"], second["scheduleId"]):
                        _body(
                            client.patch(
                                f"{schedule_base}/{sid}",
                                headers=_headers(manager),
                                json={"status": 0},
                            ),
                            200,
                            stage,
                        )
                    call("PATCH", f"/api/admin/course-categories/{category_id}", {"status": 0})
                    call("PUT", f"/api/admin/users/{coach_id}/store", {"storeId": store_id})
                    call("DELETE", f"/api/admin/stores/{store_id}", status=409)
                    call("DELETE", f"/api/admin/users/{coach_id}")
                    call("DELETE", f"/api/admin/users/{coach_id}")
                    call("PATCH", f"/api/admin/users/{coach_id}", {"user": {"status": 1}})
                    _body(client.get("/api/me", headers=_headers(coach_token)), 401, stage)
                    # 清理排期后课程及分类才能物理删除；人员门店历史仍保留。
                    for sid in (first["scheduleId"], second["scheduleId"]):
                        _body(
                            client.delete(f"{schedule_base}/{sid}", headers=_headers(manager)),
                            200,
                            stage,
                        )
                    call("DELETE", f"/api/admin/courses/{course_id}")
                    call("DELETE", f"/api/admin/courses/{adjacent['courseId']}")
                    call("DELETE", f"/api/admin/course-categories/{category_id}")
                    call(
                        "PATCH",
                        f"/api/admin/users/{member_id}",
                        {"user": {"username": "SyntheticLiveRenamed"}},
                    )
                stage = "完整进程重启与持久旧会话失效"
                with _running_service(settings, log) as client:
                    _body(client.get("/api/me", headers=_headers(coach_token)), 401, stage)
                    persisted = _body(
                        client.get(f"/api/admin/users/{member_id}", headers=headers), 200, stage
                    )["data"]
                    _safe(persisted)
                    _require(
                        persisted["user"]["username"] == "SyntheticLiveRenamed"
                        and persisted["profile"]["level"] == 4,
                        stage,
                    )
                    _login(client, "SyntheticLiveRenamed", password)
                    call("GET", "/api/admin/statistics")
        report.update(
            result="passed",
            browserVerified=False,
            checks=[
                "Formal Alembic file SQLite and random cost12 credentials",
                "Nine admin user/statistic operations, safe output and current-store binding",
                "Batch failure rollback, casefold uniqueness, self/last-admin protections",
                "Eight resources and forty CRUD operations, authority province and FK409",
                "Atomic future duration update/conflict rollback and coach/course/category guards",
                "Deactivate/reactivate old-token invalidation survives complete process restart",
            ],
        )
    except Exception:
        report.update(result="failed", stage=stage)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
