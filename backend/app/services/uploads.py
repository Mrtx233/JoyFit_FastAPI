"""上传持久归属、UTC日配额和文件发布的业务工作单元。"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime, timedelta
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import authenticate_user
from app.core.transactions import transaction
from app.models import UploadedImage, UserProfile
from app.repositories.uploads import daily_upload_count, uploaded_image
from app.schemas.uploads import UploadImage
from app.services.image_storage import (
    decode_image,
    directory_usage,
    publish_image,
    read_image,
    safe_avatar_root,
    storage_lock,
)


def store_uploaded_image(
    session: Session, token: str, settings: Settings, stream: BinaryIO
) -> UploadImage:
    # Pillow解码、磁盘操作和锁等待均由同步线程执行。
    image = decode_image(stream)
    image_id = uuid4().hex + image.extension
    published = False
    with storage_lock(settings.avatar_dir, settings.upload_lock_timeout_seconds):
        try:
            with transaction(session, immediate=True):
                principal = authenticate_user(session, token, settings)
                if "profile:upload" not in principal.permissions:
                    raise ApiError(403)
                now = datetime.now(UTC)
                start = now.replace(hour=0, minute=0, second=0, microsecond=0)
                end = start + timedelta(days=1)
                if daily_upload_count(session, principal.user_id, start, end) >= (
                    settings.upload_daily_limit
                ):
                    raise ApiError(
                        429,
                        headers={
                            "Retry-After": str(max(1, math.ceil((end - now).total_seconds())))
                        },
                    )
                used_bytes, used_files = directory_usage(settings.avatar_dir)
                if (
                    used_bytes + len(image.data) > settings.upload_max_bytes
                    or used_files + 1 > settings.upload_max_files
                ):
                    raise ApiError(507)
                row = UploadedImage(
                    image_id=image_id,
                    user_id=principal.user_id,
                    content_type=image.content_type,
                    width=image.width,
                    height=image.height,
                    size_bytes=len(image.data),
                    created_at=now,
                )
                session.add(row)
                session.flush()
                result = UploadImage.model_validate(
                    {
                        "imageId": image_id,
                        "url": f"/uploads/avatar/{image_id}",
                        "contentType": image.content_type,
                        "width": image.width,
                        "height": image.height,
                        "size": len(image.data),
                    }
                )
                publish_image(settings.avatar_dir, image_id, image.data)
                published = True
            return result
        except BaseException:
            if published:
                _clean_failed_publication(session, settings, image_id)
            raise


def _clean_failed_publication(session: Session, settings: Settings, image_id: str) -> None:
    # 提交结果若未知，先在新事务中核对。不可删除已提交的图片或盲目重放。
    try:
        session.rollback()
        persisted = uploaded_image(session, image_id) is not None
        session.rollback()
        if not persisted:
            (safe_avatar_root(settings.avatar_dir) / image_id).unlink(missing_ok=True)
    except Exception:
        # 无法核实时保留文件；真实目录扫描仍计入配额，且无归属不能新绑定。
        logging.getLogger("joyfit.uploads").error("上传失败后的文件需在维护窗口核对")


def validate_avatar_binding(
    session: Session,
    user_id: int,
    profile: UserProfile | None,
    value: str | None,
    settings: Settings,
) -> None:
    if value is None:
        return
    image_id = value.removeprefix("/uploads/avatar/")
    # 已有绑定兼容迁移图片；新绑定必须有当前账号的持久上传记录。
    if profile is None or profile.avatar_url != value:
        row = uploaded_image(session, image_id)
        if row is None or row.user_id != user_id:
            raise ApiError(403)
    read_image(settings.avatar_dir, image_id)
