"""图片归属及UTC区间内每日计量查询；事务由上传服务管理。"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import UploadedImage


def uploaded_image(session: Session, image_id: str) -> UploadedImage | None:
    return session.get(UploadedImage, image_id)


def daily_upload_count(session: Session, user_id: int, start: datetime, end: datetime) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(UploadedImage)
            .where(
                UploadedImage.user_id == user_id,
                UploadedImage.created_at >= start,
                UploadedImage.created_at < end,
            )
        )
        or 0
    )
