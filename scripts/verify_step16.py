"""步骤16隔离真实服务/代理/浏览器验收；凭据仅经stdin传递，输出脱敏摘要。"""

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
from pathlib import Path
from typing import Any, TextIO

import httpx
from verify_step11 import PROJECT_ROOT, _free_port, _require, _running_service

from app.core.config import Settings
from app.data_setup.demo import init_demo
from app.db.migrations import migrate_database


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
        key: value for key, value in os.environ.items() if not key.upper().startswith("JOYFIT_")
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
        [str(node), str(PROJECT_ROOT / "scripts/verify_step16_browser.mjs")],
        cwd=PROJECT_ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=log,
        text=True,
    )
    try:
        output, _ = process.communicate(json.dumps(payload), timeout=180)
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


def main() -> int:
    args = _arguments()
    report: dict[str, Any] = {
        "step": "16",
        "transport": "real Uvicorn, Vite proxy and Playwright Chromium",
        "result": "failed",
        "networkMock": False,
        "loginFormVerified": False,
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
        with tempfile.TemporaryDirectory(prefix="joyfit-step16-") as directory:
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
                report.update(result="passed", artifactsPersisted=args.artifacts_dir is not None)
    except Exception:
        report.update(result="failed", stage=stage)
    if args.artifacts_dir is not None and artifacts is not None:
        try:
            (artifacts / "step16-browser-summary.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except OSError:
            report.update(result="failed", stage="保存脱敏验收摘要")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
