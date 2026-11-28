"""步骤13真实店长本店业务与重启验收，只输出脱敏摘要。"""

from __future__ import annotations

import io
import json
import secrets
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

from PIL import Image
from verify_step11 import _body, _headers, _login, _require, _running_service

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.migrations import migrate_database


def main() -> int:
    report: dict[str, Any] = {
        "step": "13",
        "transport": "real Uvicorn HTTP and full restart",
        "browserVerified": False,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step13-") as directory:
            scratch = Path(directory)
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                log_level="ERROR",
            )
            password = secrets.token_urlsafe(24)
            with (
                (scratch / "service.log").open("w+", encoding="utf-8") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                migrate_database(settings.database_path)
                init_demo(settings.database_path, password)
                with _running_service(settings, log) as client:
                    manager, _ = _login(client, "joyfit_demo_manager_a", password)
                    other_manager, _ = _login(client, "joyfit_demo_manager_b", password)
                    member, member_id = _login(client, "joyfit_demo_member_a", password)
                    _, other_id = _login(client, "joyfit_demo_member_b", password)
                    headers = _headers(manager)
                    _body(client.get("/api/manager/store"), 401, "匿名拒绝")
                    _body(
                        client.get("/api/manager/store", headers=_headers(member)), 403, "角色边界"
                    )
                    store = _body(
                        client.get("/api/manager/store", headers=headers), 200, "当前本店"
                    )["data"]
                    other_store = _body(
                        client.get("/api/manager/store", headers=_headers(other_manager)),
                        200,
                        "独立本店",
                    )["data"]
                    _require(store["storeId"] != other_store["storeId"], "店长隔离")
                    users = _body(
                        client.get("/api/manager/store/users", headers=headers, params={"size": 1}),
                        200,
                        "人员SQL分页",
                    )["data"]
                    counts = _body(
                        client.get("/api/manager/store/user-counts", headers=headers),
                        200,
                        "人员计数",
                    )["data"]
                    _require(
                        users["total"] == counts["total"] == 2
                        and counts["members"] == counts["coaches"] == 1
                        and len(users["records"]) == 1,
                        "一致口径",
                    )
                    _body(
                        client.get(
                            "/api/manager/store/users",
                            headers=headers,
                            params={"storeId": other_store["storeId"]},
                        ),
                        400,
                        "禁止门店注入",
                    )
                    _body(
                        client.patch(
                            "/api/manager/store",
                            headers=headers,
                            json={"provinceId": other_store["provinceId"]},
                        ),
                        400,
                        "禁止省份变更",
                    )
                    image = io.BytesIO()
                    Image.new("RGB", (2, 3), "red").save(image, format="PNG")
                    upload = _body(
                        client.post(
                            "/api/uploads/images",
                            headers=headers,
                            files={"file": ("synthetic.png", image.getvalue(), "image/png")},
                        ),
                        200,
                        "真实图片上传",
                    )["data"]
                    updated = _body(
                        client.patch(
                            "/api/manager/store",
                            headers=headers,
                            json={
                                "storeName": "合成本店验收名称",
                                "storeImageUrl": upload["url"],
                                "city": None,
                                "storeLng": 121.123456,
                                "storeLat": 31.123456,
                            },
                        ),
                        200,
                        "本店白名单更新",
                    )["data"]
                    _require(
                        updated["storeId"] == store["storeId"]
                        and updated["city"] is None
                        and updated["storeLng"] == 121.123456,
                        "清空及坐标",
                    )
                    membership = {
                        "joinTime": "2026-11-29T09:12:13+08:00",
                        "expireDate": "2027-11-29",
                    }
                    saved = _body(
                        client.put(
                            f"/api/manager/members/{member_id}/membership",
                            headers=headers,
                            json=membership,
                        ),
                        200,
                        "本店会员期限",
                    )["data"]
                    _require(saved == {"userId": member_id, **membership}, "会员期限精确回写")
                    _body(
                        client.put(
                            f"/api/manager/members/{other_id}/membership",
                            headers=headers,
                            json=membership,
                        ),
                        403,
                        "跨店拒绝",
                    )
                    _body(
                        client.put(
                            f"/api/manager/members/{member_id}/membership",
                            headers=headers,
                            json={**membership, "level": 5},
                        ),
                        400,
                        "禁止等级注入",
                    )
                    profile = _body(
                        client.get("/api/me/profile", headers=_headers(member)), 200, "本人档案可见"
                    )["data"]
                    _require(profile["expireDate"] == membership["expireDate"], "共享持久档案")
                with _running_service(settings, log) as client:
                    current = _body(
                        client.get("/api/manager/store", headers=headers), 200, "重启本店持久"
                    )["data"]
                    _require(
                        current["storeName"] == "合成本店验收名称"
                        and current["storeImageUrl"] == upload["url"],
                        "门店图片持久",
                    )
                    _require(client.get(upload["url"]).status_code == 200, "重启图片可读")
                    rows = _body(
                        client.get("/api/manager/store/users", headers=headers), 200, "重启期限持久"
                    )["data"]["records"]
                    _require(
                        next(row for row in rows if row["userId"] == member_id)["expireDate"]
                        == membership["expireDate"],
                        "期限持久",
                    )
                    cleared = _body(
                        client.put(
                            f"/api/manager/members/{member_id}/membership",
                            headers=headers,
                            json={"joinTime": None, "expireDate": None},
                        ),
                        200,
                        "显式期限清空",
                    )["data"]
                    _require(
                        cleared == {"userId": member_id, "joinTime": None, "expireDate": None},
                        "清空回写",
                    )
        report.update(
            result="passed",
            checks=[
                "Formal Alembic temporary SQLite, random BCrypt cost12 accounts",
                "Five manager operations and trusted store",
                "Staff SQL pagination and consistent counts",
                "Store upload/binding and null/coordinates",
                "Membership dates, cross-store403, immutable level",
                "Full restart preserves store/image/membership",
            ],
        )
    except Exception:
        report.update(result="failed", stage="隔离店长真实HTTP验收失败")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
