"""隔离文件库与真实Uvicorn进程的步骤09验收；仅输出脱敏结果。"""

from __future__ import annotations

import io
import json
import os
import re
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

import bcrypt  # noqa: E402
import httpx  # noqa: E402
from PIL import Image, PngImagePlugin  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.data_setup.catalog import init_catalog  # noqa: E402
from app.db.engine import create_sqlite_engine  # noqa: E402
from app.db.migrations import migrate_database  # noqa: E402
from app.models import UploadedImage, User  # noqa: E402

_IMAGE_BYTES = 5 * 1024 * 1024
_MARKER = "step09 synthetic private metadata"


class VerificationFailure(Exception):
    """仅记录固定的验收步骤名，不携带响应、凭据或底层异常。"""


def _require(condition: bool, step: str) -> None:
    if not condition:
        raise VerificationFailure(step)


def _json_response(response: httpx.Response, status: int, step: str) -> dict[str, Any]:
    _require(response.status_code == status, step)
    data: dict[str, Any] = response.json()
    _require(data.get("code") == status, step)
    return data


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _credentials() -> list[tuple[str, str]]:
    return [("Step09_" + secrets.token_hex(6), secrets.token_urlsafe(24)) for _ in range(2)]


def _prepare_database(settings: Settings, credentials: list[tuple[str, str]]) -> None:
    migrate_database(settings.database_path)
    init_catalog(settings.database_path)
    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session, session.begin():
            for user_id, (username, password) in enumerate(credentials, start=1):
                session.add(
                    User(
                        user_id=user_id,
                        role_id=3,
                        username=username,
                        password=bcrypt.hashpw(password.encode(), bcrypt.gensalt(12)).decode(),
                        status=1,
                        auth_version=1,
                    )
                )
    finally:
        engine.dispose()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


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
            "JOYFIT_UPLOAD_DAILY_LIMIT": "2",
            "JOYFIT_UPLOAD_MAX_FILES": "3",
            "JOYFIT_LOG_LEVEL": "ERROR",
        }
    )
    # 禁止读取项目本地.env；子进程只接收此处显式构造的合成配置。
    child_code = (
        "from app.core.config import Settings; "
        "Settings.model_config['env_file'] = None; "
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
                    live = client.get("/api/health/live")
                    ready = client.get("/api/health/ready")
                    if live.status_code == ready.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                _require(time.monotonic() < deadline, "真实服务就绪")
                time.sleep(0.05)
            yield client
    finally:
        # 仅清理本脚本持有的进程句柄，不按名称或端口结束其他进程。
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _login(client: httpx.Client, credential: tuple[str, str]) -> str:
    response = client.post(
        "/api/auth/login", json={"username": credential[0], "password": credential[1]}
    )
    body = _json_response(response, 200, "生产BCrypt凭据登录")
    token = body["data"]["token"]
    _require(isinstance(token, str), "生产BCrypt凭据登录")
    return str(token)


def _image_bytes(image_format: str) -> bytes:
    stream = io.BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("PrivateNote", _MARKER)
    exif = Image.Exif()
    exif[270] = _MARKER
    with Image.new("RGB", (11, 7), "white") as image:
        image.save(
            stream,
            format=image_format,
            pnginfo=metadata,
            exif=exif,
            icc_profile=_MARKER.encode(),
        )
    return stream.getvalue()


def _upload(client: httpx.Client, token: str, data: bytes, *, status: int = 200) -> dict[str, Any]:
    response = client.post(
        "/api/uploads/images",
        headers=_headers(token),
        files={"file": ("../../untrusted-client-name.html", data, "text/html")},
    )
    return _json_response(response, status, "真实图片上传及配额")


def _check_image(client: httpx.Client, uploaded: dict[str, Any], image_format: str) -> None:
    step = "规范读取重编码与元数据清理"
    extension, content_type = (
        ("png", "image/png") if image_format == "PNG" else ("jpg", "image/jpeg")
    )
    _require(set(uploaded) == {"imageId", "url", "contentType", "width", "height", "size"}, step)
    image_id = str(uploaded["imageId"])
    _require(re.fullmatch(r"[0-9a-f]{32}\." + extension, image_id) is not None, step)
    _require(uploaded["url"] == f"/uploads/avatar/{image_id}", step)
    _require(uploaded["contentType"] == content_type, step)
    _require((uploaded["width"], uploaded["height"]) == (11, 7), step)
    response = client.get(str(uploaded["url"]))
    _require(response.status_code == 200, step)
    _require(response.headers.get("content-type") == content_type, step)
    _require(len(response.content) == uploaded["size"], step)
    _require(_MARKER.encode() not in response.content, step)
    with Image.open(io.BytesIO(response.content)) as image:
        image.load()
        _require(image.format == image_format and image.size == (11, 7), step)
        _require(not image.getexif() and "icc_profile" not in image.info, step)

    for prefix in ("/uploads/avatar/", "/avatar/"):
        url = prefix + image_id
        read = client.get(url)
        _require(read.status_code == 200 and read.content == response.content, "两类读取别名")
        head = client.head(url)
        _require(head.status_code == 200 and head.content == b"", "两类HEAD读取")
        _require(head.headers.get("content-length") == str(uploaded["size"]), "HEAD长度")
        _require(head.headers.get("content-type") == content_type, "HEAD内容类型")
        _require(head.headers.get("x-content-type-options") == "nosniff", "静态安全头")
        for method in ("GET", "HEAD"):
            cached = client.request(
                method, url, headers={"If-None-Match": "W/" + read.headers["etag"]}
            )
            _require(cached.status_code == 304 and cached.content == b"", "缓存条件响应")
        _json_response(client.get(prefix + "missing.png"), 404, "真实缺图404")


def _chunked_oversize(client: httpx.Client, token: str) -> None:
    boundary = "step09-isolated-body-check"

    def chunks() -> Iterator[bytes]:
        yield (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="large.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        remaining = _IMAGE_BYTES + 65536 + 1
        while remaining:
            size = min(65536, remaining)
            yield bytes(size)
            remaining -= size
        yield f"\r\n--{boundary}--\r\n".encode()

    response = client.post(
        "/api/uploads/images",
        headers={
            **_headers(token),
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        content=chunks(),
    )
    _json_response(response, 413, "真实chunked请求体上限")


def _verify(settings: Settings, log: TextIO) -> list[str]:
    credentials = _credentials()
    _prepare_database(settings, credentials)
    png, jpeg = _image_bytes("PNG"), _image_bytes("JPEG")
    with _running_service(settings, log) as client:
        tokens = [_login(client, credential) for credential in credentials]
        _json_response(
            client.post("/api/uploads/images", files={"file": ("anonymous.png", png, "image/png")}),
            401,
            "匿名上传拒绝",
        )
        _upload(client, tokens[0], b"<html>not an image</html>", status=415)
        _chunked_oversize(client, tokens[0])
        uploaded = [_upload(client, tokens[0], raw)["data"] for raw in (png, jpeg)]
        for data, image_format in zip(uploaded, ("PNG", "JPEG"), strict=True):
            _check_image(client, data, image_format)
        _json_response(
            client.patch(
                "/api/me/profile",
                headers=_headers(tokens[0]),
                json={"avatarUrl": uploaded[0]["url"]},
            ),
            200,
            "本人上传头像绑定",
        )
        _json_response(
            client.patch(
                "/api/me/profile",
                headers=_headers(tokens[1]),
                json={"avatarUrl": uploaded[0]["url"]},
            ),
            403,
            "他人上传头像绑定拒绝",
        )

    # 完整停止后用同一临时文件库启动新进程，使用先前有效会话验证持久归属。
    with _running_service(settings, log) as restarted:
        profile = _json_response(
            restarted.get("/api/me/profile", headers=_headers(tokens[0])), 200, "重启后头像持久化"
        )
        _require(profile["data"]["avatarUrl"] == uploaded[0]["url"], "重启后头像持久化")
        _json_response(
            restarted.patch(
                "/api/me/profile",
                headers=_headers(tokens[0]),
                json={"avatarUrl": uploaded[1]["url"]},
            ),
            200,
            "重启后未绑定上传归属持久化",
        )
        _json_response(
            restarted.patch(
                "/api/me/profile",
                headers=_headers(tokens[1]),
                json={"avatarUrl": uploaded[1]["url"]},
            ),
            403,
            "重启后他人上传绑定拒绝",
        )
        limited = restarted.post(
            "/api/uploads/images",
            headers=_headers(tokens[0]),
            files={"file": ("daily.png", png, "image/png")},
        )
        _json_response(limited, 429, "重启后UTC日配额")
        retry_after = limited.headers.get("retry-after", "")
        _require(retry_after.isdigit() and 1 <= int(retry_after) <= 86400, "日配额Retry-After")
        _upload(restarted, tokens[1], png)
        _upload(restarted, tokens[1], png, status=507)

    engine = create_sqlite_engine(settings.database_path)
    try:
        with Session(engine) as session:
            count = session.scalar(select(func.count()).select_from(UploadedImage))
            _require(count == 3, "失败请求不新增持久归属")
    finally:
        engine.dispose()
    _require(len(list(settings.avatar_dir.iterdir())) == 3, "失败请求无部分文件")
    return [
        "正式Alembic临时文件库与生产BCrypt登录",
        "真实Uvicorn进程与HTTPX请求",
        "匿名401与伪HTML415",
        "真实chunked请求体413",
        "PNG/JPEG真实重编码及元数据清理",
        "客户端文件名和MIME不决定存储类型",
        "规范与旧别名GET和HEAD",
        "ETag条件304与真实缺图404",
        "本人头像绑定与他人403",
        "完整进程重启后头像及上传归属持久化",
        "重启后UTC日配额429与Retry-After",
        "实际目录文件配额507及失败无部分文件",
        "按Popen句柄清理全部服务及临时文件库",
    ]


def main() -> int:
    report: dict[str, Any] = {
        "step": "09",
        "python": sys.version.split()[0],
        "dependencies": {
            package: version(package)
            for package in (
                "fastapi",
                "pillow",
                "sqlalchemy",
                "bcrypt",
                "httpx",
                "uvicorn",
                "alembic",
            )
        },
        "database": "isolated Alembic file SQLite",
        "transport": "real local HTTP; full process restart",
    }
    try:
        with tempfile.TemporaryDirectory(prefix="joyfit-step09-service-") as directory:
            scratch = Path(directory).resolve()
            settings = Settings(
                _env_file=None,
                jwt_secret=secrets.token_urlsafe(48),
                runtime_dir=scratch / "runtime",
                upload_daily_limit=2,
                upload_max_files=3,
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
        report.update({"result": "failed", "stage": "隔离真实服务验收出现未预期错误"})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
