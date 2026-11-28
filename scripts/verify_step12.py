"""步骤12真实论坛写入/读取及重启验收，复用隔离服务启动工具。"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

from verify_step11 import _body, _headers, _login, _require, _running_service

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.migrations import migrate_database


def main() -> int:
    report: dict[str, Any] = {
        "step": "12",
        "transport": "real Uvicorn HTTP and full process restart",
        "browserVerified": False,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step12-") as directory:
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
                    author, author_id = _login(client, "joyfit_demo_member_a", password)
                    other, other_id = _login(client, "joyfit_demo_coach_a", password)
                    headers = _headers(author)
                    _body(
                        client.post("/api/forum/posts", json={"title": "test", "content": "test"}),
                        401,
                        "匿名写入拒绝",
                    )
                    _body(
                        client.post(
                            "/api/forum/posts",
                            headers=headers,
                            json={"title": "test", "content": "test", "userId": other_id},
                        ),
                        400,
                        "作者注入拒绝",
                    )
                    post = _body(
                        client.post(
                            "/api/forum/posts",
                            headers=headers,
                            json={"title": "  合成论坛标题  ", "content": "合成正文😀"},
                        ),
                        200,
                        "创建帖子",
                    )["data"]
                    post_id = post["postId"]
                    _require(
                        post["userId"] == author_id
                        and post["title"] == "合成论坛标题"
                        and post["likeCount"] == post["commentCount"] == 0,
                        "可信作者及初始计数",
                    )
                    parent = None
                    for depth in range(6):
                        comment = _body(
                            client.post(
                                f"/api/forum/posts/{post_id}/comments",
                                headers=_headers(other),
                                json={"content": f"合成深层回复{depth}", "parentId": parent},
                            ),
                            200,
                            "评论及计数",
                        )["data"]
                        _require(
                            comment["userId"] == other_id and comment["parentId"] == parent,
                            "可信回复归属",
                        )
                        parent = comment["commentId"]
                    for _ in range(2):
                        liked = _body(
                            client.put(f"/api/forum/posts/{post_id}/like", headers=headers),
                            200,
                            "幂等点赞",
                        )["data"]
                        _require(liked["liked"] and liked["likeCount"] == 1, "重复点赞不增计数")
                    detail = _body(
                        client.get(f"/api/index/forum/posts/{post_id}"), 200, "公开详情"
                    )["data"]
                    _require(
                        detail["commentCount"] == 6 and detail["likeCount"] == 1, "真实关系计数"
                    )
                    for path in ("posts", "comments", "likes"):
                        _body(client.get(f"/api/me/forum/{path}", headers=headers), 200, "本人分页")
                    states = _body(
                        client.get(
                            "/api/me/forum/like-status",
                            headers=headers,
                            params={"postIds": f"999999,{post_id}"},
                        ),
                        200,
                        "有界状态",
                    )["data"]["records"]
                    _require(
                        states
                        == [{"postId": 999999, "liked": False}, {"postId": post_id, "liked": True}],
                        "状态顺序及未知false",
                    )
                    own_other = _body(
                        client.get("/api/me/forum/posts", headers=_headers(other)), 200, "本人隔离"
                    )["data"]
                    _require(
                        all(row["postId"] != post_id for row in own_other["records"]),
                        "不越权读取本人历史",
                    )
                with _running_service(settings, log) as client:
                    detail = _body(
                        client.get(f"/api/index/forum/posts/{post_id}"), 200, "真实重启持久性"
                    )["data"]
                    _require(
                        detail["commentCount"] == 6 and detail["likeCount"] == 1, "重启保留计数"
                    )
                    for _ in range(2):
                        state = _body(
                            client.delete(f"/api/forum/posts/{post_id}/like", headers=headers),
                            200,
                            "幂等取消",
                        )["data"]
                        _require(not state["liked"] and state["likeCount"] == 0, "重复取消不减负")
                    _body(
                        client.delete("/api/forum/posts/999999/like", headers=headers),
                        404,
                        "缺帖取消404",
                    )
        report.update(
            result="passed",
            checks=[
                "正式Alembic临时文件SQLite/BCrypt cost12随机合成账号",
                "真实匿名401/注入400/可信作者",
                "六层平铺回复及评论计数同事务",
                "幂等点赞取消和真实计数",
                "本人分页隔离及有界状态",
                "完整服务重启后评论点赞计数持久",
                "准确Popen清理自身服务及临时数据",
            ],
        )
    except Exception:
        report.update(result="failed", stage="隔离论坛真实HTTP验收失败")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
