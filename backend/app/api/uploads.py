"""上传需专用写权限，兼容图片读取始终保持公开且有界。"""

import errno
from hashlib import sha256
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AuthenticatedUser, bearer_token, require_permission
from app.db.session import get_write_session
from app.schemas.common import Envelope, ErrorEnvelope
from app.schemas.uploads import UploadImage
from app.services.image_storage import read_image
from app.services.uploads import store_uploaded_image

router = APIRouter(tags=["images"])
UploadWriter = Annotated[AuthenticatedUser, Depends(require_permission("profile:upload"))]
WriteSession = Annotated[Session, Depends(get_write_session)]
_IMAGE_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"content": {"image/png": {}, "image/jpeg": {}}},
    304: {"description": "未修改"},
    404: {"model": ErrorEnvelope, "description": "图片不存在"},
}


@router.post(
    "/api/uploads/images",
    response_model=Envelope[UploadImage],
    responses={
        status: {"model": ErrorEnvelope, "description": description}
        for status, description in {
            401: "需要登录",
            403: "权限不足",
            413: "请求内容过大",
            415: "图片内容类型不支持",
            429: "当日上传数量超限",
            503: "暂不可用",
            507: "存储空间不足",
        }.items()
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "additionalProperties": False,
                        "properties": {"file": {"type": "string", "format": "binary"}},
                    }
                }
            },
        }
    },
)
async def upload_image(
    request: Request, current_user: UploadWriter, session: WriteSession
) -> Envelope[UploadImage]:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != (
        "multipart/form-data"
    ):
        raise ApiError(400)
    # max_fields=0拒绝额外表单字段；文件自动关闭，失败也不遗留spool文件。
    try:
        async with request.form(max_files=1, max_fields=0) as form:
            entries = list(form.multi_items())
            if (
                len(entries) != 1
                or entries[0][0] != "file"
                or not isinstance(entries[0][1], UploadFile)
            ):
                raise ApiError(400)
            file = entries[0][1]
            result = await run_in_threadpool(
                store_uploaded_image,
                session,
                bearer_token(request.headers.get("Authorization")),
                cast(Settings, request.app.state.settings),
                file.file,
            )
    except OSError as error:
        raise ApiError(507 if error.errno in {errno.ENOSPC, errno.EDQUOT} else 503) from None
    return Envelope(code=200, message="操作成功", data=result)


@router.get(
    "/uploads/avatar/{imageId}",
    response_class=Response,
    responses=_IMAGE_RESPONSES,
)
@router.head(
    "/uploads/avatar/{imageId}",
    response_class=Response,
    responses=_IMAGE_RESPONSES,
)
@router.get(
    "/avatar/{imageId}",
    response_class=Response,
    responses=_IMAGE_RESPONSES,
)
@router.head(
    "/avatar/{imageId}",
    response_class=Response,
    responses=_IMAGE_RESPONSES,
)
def get_image(request: Request, imageId: str) -> Response:
    settings = cast(Settings, request.app.state.settings)
    data, content_type = read_image(settings.avatar_dir, imageId)
    etag = '"' + sha256(data).hexdigest() + '"'
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    }
    condition = request.headers.get("if-none-match")
    if condition and any(
        value.strip().removeprefix("W/") in {etag, "*"} for value in condition.split(",")
    ):
        return Response(status_code=304, headers=headers)
    headers["Content-Length"] = str(len(data))
    return Response(
        content=b"" if request.method == "HEAD" else data,
        media_type=content_type,
        headers=headers,
    )
