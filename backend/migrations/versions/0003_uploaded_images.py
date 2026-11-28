"""上传图片的持久归属与UTC日配额计量

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sys_uploaded_image",
        sa.Column("image_id", sa.String(64), nullable=False, primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
        ),
        sa.CheckConstraint(
            "typeof(image_id) = 'text' AND length(image_id) = 36 "
            "AND instr(image_id, char(0)) = 0 "
            "AND substr(image_id, 1, 32) NOT GLOB '*[^0-9a-f]*' "
            "AND substr(image_id, 33) IN ('.png', '.jpg')",
            name="image_id_value",
        ),
        sa.CheckConstraint("typeof(user_id) = 'integer' AND user_id >= 1", name="user_id_value"),
        sa.CheckConstraint(
            "(content_type = 'image/png' AND substr(image_id, 33) = '.png') OR "
            "(content_type = 'image/jpeg' AND substr(image_id, 33) = '.jpg')",
            name="content_type_value",
        ),
        sa.CheckConstraint(
            "typeof(width) = 'integer' AND width >= 1 AND width <= 4096", name="width_value"
        ),
        sa.CheckConstraint(
            "typeof(height) = 'integer' AND height >= 1 AND height <= 4096", name="height_value"
        ),
        sa.CheckConstraint("width * height <= 16000000", name="pixel_limit"),
        sa.CheckConstraint(
            "typeof(size_bytes) = 'integer' AND size_bytes >= 1 AND size_bytes <= 5242880",
            name="size_bytes_value",
        ),
        sa.CheckConstraint(
            "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
            "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
            "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
            "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
            "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at, "
            "1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at, "
            "1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
            "GLOB '*[^0-9]*'",
            name="created_at_datetime",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["sys_user.user_id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_sys_uploaded_image_user_created", "sys_uploaded_image", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_sys_uploaded_image_user_created", table_name="sys_uploaded_image")
    op.drop_table("sys_uploaded_image")
