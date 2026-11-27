"""与数据写入同事务的初始化/导入凭据，不存放凭据或原始个人资料。"""

from sqlalchemy import CheckConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, datetime_check, integer_check, text_check


class DataBatch(CreatedAtMixin, Base):
    __tablename__ = "sys_data_batch"
    __table_args__ = (
        integer_check("id", 1),
        CheckConstraint("kind IN ('catalog', 'demo', 'legacy-import')", name="kind_value"),
        text_check("batch_key", 100),
        text_check("mode", 32, nullable=True),
        CheckConstraint(
            "typeof(source_digest) = 'text' AND length(source_digest) = 64 "
            "AND instr(source_digest, char(0)) = 0 AND source_digest NOT GLOB '*[^0-9a-f]*'",
            name="source_digest_hex",
        ),
        datetime_check("created_at"),
        UniqueConstraint("batch_key", name="uq_sys_data_batch_key"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    batch_key: Mapped[str] = mapped_column(String(100))
    mode: Mapped[str | None] = mapped_column(String(32))
    source_digest: Mapped[str] = mapped_column(String(64))
    manifest_json: Mapped[str] = mapped_column(Text)
