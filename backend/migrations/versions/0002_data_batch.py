"""数据初始化和隔离导入批次

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sys_data_batch",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("batch_key", sa.String(100), nullable=False),
        sa.Column("mode", sa.String(32), nullable=True),
        sa.Column("source_digest", sa.String(64), nullable=False),
        sa.Column("manifest_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
        ),
        sa.CheckConstraint("typeof(id) = 'integer' AND id >= 1", name="id_value"),
        sa.CheckConstraint("kind IN ('catalog', 'demo', 'legacy-import')", name="kind_value"),
        sa.CheckConstraint(
            "typeof(batch_key) = 'text' AND length(batch_key) BETWEEN 1 AND 100 "
            "AND instr(batch_key, char(0)) = 0 AND length(trim(batch_key)) >= 1",
            name="batch_key_length",
        ),
        sa.CheckConstraint(
            "mode IS NULL OR (typeof(mode) = 'text' AND length(mode) BETWEEN 1 AND 32 "
            "AND instr(mode, char(0)) = 0 AND length(trim(mode)) >= 1)",
            name="mode_length",
        ),
        sa.CheckConstraint(
            "typeof(source_digest) = 'text' AND length(source_digest) = 64 "
            "AND instr(source_digest, char(0)) = 0 AND source_digest NOT GLOB '*[^0-9a-f]*'",
            name="source_digest_hex",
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
        sa.UniqueConstraint("batch_key", name="uq_sys_data_batch_key"),
        sqlite_autoincrement=True,
    )


def downgrade() -> None:
    op.drop_table("sys_data_batch")
