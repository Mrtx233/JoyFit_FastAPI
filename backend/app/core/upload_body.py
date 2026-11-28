"""在multipart解析和临时文件创建之前限制上传请求总字节数。"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import _error_response

MAX_UPLOAD_BODY_BYTES = 5 * 1024 * 1024 + 64 * 1024


class UploadBodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path", "").rstrip("/") != "/api/uploads/images"
        ):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        declared = headers.get(b"content-length")
        if declared is not None:
            if not declared.isdigit() or len(declared) > 20:
                await _error_response(400)(scope, receive, send)
                return
            if int(declared) > MAX_UPLOAD_BODY_BYTES:
                await _error_response(413)(scope, receive, send)
                return

        # 有界预读避免底层receive异常穿过BaseHTTPMiddleware任务组后变为500；
        # 在multipart解析前终止，失败不会创建spool临时文件。
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_UPLOAD_BODY_BYTES:
                await _error_response(413)(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        replayed = False

        async def limited_receive() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, limited_receive, send)
