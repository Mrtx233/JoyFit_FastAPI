"""不可变上传图片的持久归属和UTC每日计量；文件内容独立存放。"""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, datetime_check, integer_check


class UploadedImage(CreatedAtMixin, Base):
    __tablename__ = "sys_uploaded_image"
    __table_args__ = (
        CheckConstraint(
            "typeof(image_id) = 'text' AND length(image_id) = 36 "
            "AND instr(image_id, char(0)) = 0 "
            "AND substr(image_id, 1, 32) NOT GLOB '*[^0-9a-f]*' "
            "AND substr(image_id, 33) IN ('.png', '.jpg')",
            name="image_id_value",
        ),
        integer_check("user_id", 1),
        CheckConstraint(
            "(content_type = 'image/png' AND substr(image_id, 33) = '.png') OR "
            "(content_type = 'image/jpeg' AND substr(image_id, 33) = '.jpg')",
            name="content_type_value",
        ),
        integer_check("width", 1, 4096),
        integer_check("height", 1, 4096),
        CheckConstraint("width * height <= 16000000", name="pixel_limit"),
        integer_check("size_bytes", 1, 5242880),
        datetime_check("created_at"),
        Index("ix_sys_uploaded_image_user_created", "user_id", "created_at"),
    )

    image_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    content_type: Mapped[str] = mapped_column(String(32))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
