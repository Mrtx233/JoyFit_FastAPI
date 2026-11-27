"""SQLite初始业务与会话结构

Revision ID: 0001
Revises: 无（初始版本）
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 固定本版本的表、约束与索引；不得导入当前模型重建历史。
    op.create_table(
        "sys_permission",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        sa.Column("permission_name", sa.String(length=64), nullable=False),
        sa.Column("menu_path", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            (
                "menu_path IS NULL OR (typeof(menu_path) = 'text' AND length(menu_path) "
                "BETWEEN 1 AND 255 AND instr(menu_path, char(0)) = 0 AND "
                "length(trim(menu_path)) >= 1)"
            ),
            name=op.f("ck_sys_permission_menu_path_length"),
        ),
        sa.CheckConstraint(
            "typeof(id) = 'integer' AND id >= 1", name=op.f("ck_sys_permission_id_value")
        ),
        sa.CheckConstraint(
            (
                "typeof(permission_code) = 'text' AND length(permission_code) BETWEEN 1 AND "
                "64 AND instr(permission_code, char(0)) = 0 AND length(trim(permission_code))"
                " >= 1"
            ),
            name=op.f("ck_sys_permission_permission_code_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(permission_name) = 'text' AND length(permission_name) BETWEEN 1 AND "
                "64 AND instr(permission_name, char(0)) = 0 AND length(trim(permission_name))"
                " >= 1"
            ),
            name=op.f("ck_sys_permission_permission_name_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sys_permission")),
        sa.UniqueConstraint("permission_code", name="uq_sys_permission_code"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "sys_role",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("role_code", sa.String(length=64), nullable=False),
        sa.Column("role_name", sa.String(length=64), nullable=False),
        sa.CheckConstraint(
            (
                "(id = 1 AND role_code = 'ADMIN') OR (id = 2 AND role_code = 'MANAGER') OR "
                "(id = 3 AND role_code = 'USER') OR (id = 4 AND role_code = 'COACH')"
            ),
            name=op.f("ck_sys_role_fixed_role_identity"),
        ),
        sa.CheckConstraint(
            "typeof(id) = 'integer' AND id IN (1, 2, 3, 4)", name=op.f("ck_sys_role_id_value")
        ),
        sa.CheckConstraint(
            (
                "typeof(role_code) = 'text' AND length(role_code) BETWEEN 1 AND 64 AND "
                "instr(role_code, char(0)) = 0 AND length(trim(role_code)) >= 1"
            ),
            name=op.f("ck_sys_role_role_code_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(role_name) = 'text' AND length(role_name) BETWEEN 1 AND 64 AND "
                "instr(role_name, char(0)) = 0 AND length(trim(role_name)) >= 1"
            ),
            name=op.f("ck_sys_role_role_name_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sys_role")),
        sa.UniqueConstraint("role_code", name="uq_sys_role_code"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "sys_token_revocation",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            (
                "typeof(expires_at) = 'text' AND length(expires_at) = 26 AND "
                "instr(expires_at, char(0)) = 0 AND substr(expires_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(expires_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(expires_at, 1, 19)) IS NOT NULL AND "
                "substr(expires_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(expires_at,"
                " 1, 19)) AND date(substr(expires_at, 1, 10), '+0 days') = substr(expires_at,"
                " 1, 10) AND substr(expires_at, 20, 1) = '.' AND substr(expires_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_sys_token_revocation_expires_at_datetime"),
        ),
        sa.CheckConstraint(
            (
                "typeof(token_hash) = 'text' AND length(token_hash) = 64 AND "
                "instr(token_hash, char(0)) = 0 AND token_hash NOT "
                "GLOB '*[^0-9a-f]*'"
            ),
            name=op.f("ck_sys_token_revocation_sha256_hex"),
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_sys_token_revocation")),
    )
    with op.batch_alter_table("sys_token_revocation", schema=None) as batch_op:
        batch_op.create_index("ix_sys_token_revocation_expiry", ["expires_at"], unique=False)

    op.create_table(
        "t_action_category",
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("category_name", sa.String(length=64), nullable=False),
        sa.Column("category_image_url", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            (
                "category_image_url IS NULL OR (typeof(category_image_url) = 'text' AND "
                "length(category_image_url) BETWEEN 1 AND 255 AND instr(category_image_url, "
                "char(0)) = 0 AND length(trim(category_image_url)) >= 1)"
            ),
            name=op.f("ck_t_action_category_category_image_url_length"),
        ),
        sa.CheckConstraint(
            "typeof(category_id) = 'integer' AND category_id >= 1",
            name=op.f("ck_t_action_category_category_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(category_name) = 'text' AND length(category_name) BETWEEN 1 AND 64 "
                "AND instr(category_name, char(0)) = 0 AND length(trim(category_name)) >= 1"
            ),
            name=op.f("ck_t_action_category_category_name_length"),
        ),
        sa.PrimaryKeyConstraint("category_id", name=op.f("pk_t_action_category")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "t_activity_event",
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("tags", sa.String(length=255), nullable=True),
        sa.Column("prize", sa.String(length=100), nullable=True),
        sa.Column("scale", sa.String(length=100), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            (
                "prize IS NULL OR (typeof(prize) = 'text' AND length(prize) BETWEEN 1 AND 100"
                " AND instr(prize, char(0)) = 0 AND length(trim(prize)) >= 1)"
            ),
            name=op.f("ck_t_activity_event_prize_length"),
        ),
        sa.CheckConstraint(
            (
                "scale IS NULL OR (typeof(scale) = 'text' AND length(scale) BETWEEN 1 AND 100"
                " AND instr(scale, char(0)) = 0 AND length(trim(scale)) >= 1)"
            ),
            name=op.f("ck_t_activity_event_scale_length"),
        ),
        sa.CheckConstraint(
            (
                "tags IS NULL OR (typeof(tags) = 'text' AND length(tags) BETWEEN 1 AND 255 "
                "AND instr(tags, char(0)) = 0 AND length(trim(tags)) >= 1)"
            ),
            name=op.f("ck_t_activity_event_tags_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_activity_event_created_at_datetime"),
        ),
        sa.CheckConstraint(
            (
                "typeof(description) = 'text' AND length(description) BETWEEN 1 AND 20000 AND"
                " instr(description, char(0)) = 0 AND length(trim(description)) >= 1 AND "
                "length(CAST(description AS BLOB)) <= 65535"
            ),
            name=op.f("ck_t_activity_event_description_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(event_date) = 'text' AND length(event_date) = 10 AND "
                "instr(event_date, char(0)) = 0 AND substr(event_date, 1, 4) BETWEEN '0001' "
                "AND '9999' AND date(event_date, '+0 days') IS NOT NULL AND date(event_date, "
                "'+0 days') = event_date"
            ),
            name=op.f("ck_t_activity_event_event_date_date"),
        ),
        sa.CheckConstraint(
            "typeof(event_id) = 'integer' AND event_id >= 1",
            name=op.f("ck_t_activity_event_event_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(location) = 'text' AND length(location) BETWEEN 1 AND 255 AND "
                "instr(location, char(0)) = 0 AND length(trim(location)) >= 1"
            ),
            name=op.f("ck_t_activity_event_location_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(status) = 'text' AND length(status) BETWEEN 1 AND 32 AND "
                "instr(status, char(0)) = 0 AND length(trim(status)) >= 1"
            ),
            name=op.f("ck_t_activity_event_status_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(title) = 'text' AND length(title) BETWEEN 1 AND 255 AND instr(title, "
                "char(0)) = 0 AND length(trim(title)) >= 1"
            ),
            name=op.f("ck_t_activity_event_title_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(updated_at) = 'text' AND length(updated_at) = 26 AND "
                "instr(updated_at, char(0)) = 0 AND substr(updated_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(updated_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(updated_at, 1, 19)) IS NOT NULL AND "
                "substr(updated_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(updated_at,"
                " 1, 19)) AND date(substr(updated_at, 1, 10), '+0 days') = substr(updated_at,"
                " 1, 10) AND substr(updated_at, 20, 1) = '.' AND substr(updated_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_activity_event_updated_at_datetime"),
        ),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_t_activity_event")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_activity_event", schema=None) as batch_op:
        batch_op.create_index("ix_t_activity_event_page", ["created_at", "event_id"], unique=False)

    op.create_table(
        "t_course_category",
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("category_name", sa.String(length=64), nullable=False),
        sa.Column("category_url", sa.String(length=255), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            (
                "category_url IS NULL OR (typeof(category_url) = 'text' AND "
                "length(category_url) BETWEEN 1 AND 255 AND instr(category_url, char(0)) = 0 "
                "AND length(trim(category_url)) >= 1)"
            ),
            name=op.f("ck_t_course_category_category_url_length"),
        ),
        sa.CheckConstraint(
            (
                "description IS NULL OR (typeof(description) = 'text' AND length(description)"
                " BETWEEN 1 AND 500 AND instr(description, char(0)) = 0 AND "
                "length(trim(description)) >= 1)"
            ),
            name=op.f("ck_t_course_category_description_length"),
        ),
        sa.CheckConstraint(
            "typeof(category_id) = 'integer' AND category_id >= 1",
            name=op.f("ck_t_course_category_category_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(category_name) = 'text' AND length(category_name) BETWEEN 1 AND 64 "
                "AND instr(category_name, char(0)) = 0 AND length(trim(category_name)) >= 1"
            ),
            name=op.f("ck_t_course_category_category_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)",
            name=op.f("ck_t_course_category_status_value"),
        ),
        sa.PrimaryKeyConstraint("category_id", name=op.f("pk_t_course_category")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_course_category", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_course_category_public", ["status", "category_id"], unique=False
        )

    op.create_table(
        "t_slogan_info",
        sa.Column("slogan_id", sa.Integer(), nullable=False),
        sa.Column("slogan_name", sa.String(length=64), nullable=False),
        sa.Column("slogan_content", sa.String(length=255), nullable=False),
        sa.Column("slogan_image_url", sa.String(length=255), nullable=True),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            (
                "slogan_image_url IS NULL OR (typeof(slogan_image_url) = 'text' AND "
                "length(slogan_image_url) BETWEEN 1 AND 255 AND instr(slogan_image_url, "
                "char(0)) = 0 AND length(trim(slogan_image_url)) >= 1)"
            ),
            name=op.f("ck_t_slogan_info_slogan_image_url_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(slogan_content) = 'text' AND length(slogan_content) BETWEEN 1 AND 255"
                " AND instr(slogan_content, char(0)) = 0 AND length(trim(slogan_content)) >= "
                "1"
            ),
            name=op.f("ck_t_slogan_info_slogan_content_length"),
        ),
        sa.CheckConstraint(
            "typeof(slogan_id) = 'integer' AND slogan_id >= 1",
            name=op.f("ck_t_slogan_info_slogan_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(slogan_name) = 'text' AND length(slogan_name) BETWEEN 1 AND 64 AND "
                "instr(slogan_name, char(0)) = 0 AND length(trim(slogan_name)) >= 1"
            ),
            name=op.f("ck_t_slogan_info_slogan_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)",
            name=op.f("ck_t_slogan_info_status_value"),
        ),
        sa.PrimaryKeyConstraint("slogan_id", name=op.f("pk_t_slogan_info")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_slogan_info", schema=None) as batch_op:
        batch_op.create_index("ix_t_slogan_info_public_page", ["status", "slogan_id"], unique=False)

    op.create_table(
        "t_store_province",
        sa.Column("province_id", sa.Integer(), nullable=False),
        sa.Column("province_name", sa.String(length=64), nullable=False),
        sa.Column("center_lng_x1e6", sa.Integer(), nullable=True),
        sa.Column("center_lat_x1e6", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            (
                "center_lat_x1e6 IS NULL OR (typeof(center_lat_x1e6) = 'integer' AND "
                "center_lat_x1e6 >= -90000000 AND center_lat_x1e6 <= 90000000)"
            ),
            name=op.f("ck_t_store_province_center_lat_x1e6_value"),
        ),
        sa.CheckConstraint(
            (
                "center_lng_x1e6 IS NULL OR (typeof(center_lng_x1e6) = 'integer' AND "
                "center_lng_x1e6 >= -180000000 AND center_lng_x1e6 <= 180000000)"
            ),
            name=op.f("ck_t_store_province_center_lng_x1e6_value"),
        ),
        sa.CheckConstraint(
            "typeof(province_id) = 'integer' AND province_id >= 1",
            name=op.f("ck_t_store_province_province_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(province_name) = 'text' AND length(province_name) BETWEEN 1 AND 64 "
                "AND instr(province_name, char(0)) = 0 AND length(trim(province_name)) >= 1"
            ),
            name=op.f("ck_t_store_province_province_name_length"),
        ),
        sa.CheckConstraint(
            "(center_lng_x1e6 IS NULL) = (center_lat_x1e6 IS NULL)",
            name=op.f("ck_t_store_province_coordinate_pair"),
        ),
        sa.PrimaryKeyConstraint("province_id", name=op.f("pk_t_store_province")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "sys_role_permission",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "typeof(id) = 'integer' AND id >= 1", name=op.f("ck_sys_role_permission_id_value")
        ),
        sa.CheckConstraint(
            "typeof(permission_id) = 'integer' AND permission_id >= 1",
            name=op.f("ck_sys_role_permission_permission_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(role_id) = 'integer' AND role_id IN (1, 2, 3, 4)",
            name=op.f("ck_sys_role_permission_role_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["sys_permission.id"],
            name=op.f("fk_sys_role_permission_permission_id_sys_permission"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["sys_role.id"],
            name=op.f("fk_sys_role_permission_role_id_sys_role"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sys_role_permission")),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_sys_role_permission_pair"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("sys_role_permission", schema=None) as batch_op:
        batch_op.create_index("ix_sys_role_permission_permission", ["permission_id"], unique=False)

    op.create_table(
        "sys_user",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("username_key", sa.String(length=192), nullable=False),
        sa.Column("password", sa.String(length=128), nullable=False),
        sa.Column("real_name", sa.String(length=64), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.Column("auth_version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            (
                "phone IS NULL OR (typeof(phone) = 'text' AND length(phone) = 11 AND "
                "instr(phone, char(0)) = 0 AND "
                "substr(phone, 1, 1) = '1' AND substr(phone, 2, 1) IN "
                "('3','4','5','6','7','8','9') AND phone NOT GLOB '*[^0-9]*')"
            ),
            name=op.f("ck_sys_user_phone_format"),
        ),
        sa.CheckConstraint(
            (
                "real_name IS NULL OR (typeof(real_name) = 'text' AND length(real_name) "
                "BETWEEN 1 AND 64 AND instr(real_name, char(0)) = 0 AND "
                "length(trim(real_name)) >= 1)"
            ),
            name=op.f("ck_sys_user_real_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(auth_version) = 'integer' AND auth_version >= 1",
            name=op.f("ck_sys_user_auth_version_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(password) = 'text' AND length(password) BETWEEN 1 AND 128 AND "
                "instr(password, char(0)) = 0 AND length(trim(password)) >= 1"
            ),
            name=op.f("ck_sys_user_password_length"),
        ),
        sa.CheckConstraint(
            "typeof(role_id) = 'integer' AND role_id IN (1, 2, 3, 4)",
            name=op.f("ck_sys_user_role_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)", name=op.f("ck_sys_user_status_value")
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1", name=op.f("ck_sys_user_user_id_value")
        ),
        sa.CheckConstraint(
            (
                "typeof(username) = 'text' AND length(username) BETWEEN 1 AND 64 AND "
                "instr(username, char(0)) = 0 AND length(trim(username)) >= 1"
            ),
            name=op.f("ck_sys_user_username_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(username_key) = 'text' AND length(username_key) BETWEEN 1 AND 192 AND"
                " instr(username_key, char(0)) = 0 AND length(trim(username_key)) >= 1"
            ),
            name=op.f("ck_sys_user_username_key_length"),
        ),
        sa.CheckConstraint("username = trim(username)", name=op.f("ck_sys_user_username_trimmed")),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["sys_role.id"],
            name=op.f("fk_sys_user_role_id_sys_role"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_sys_user")),
        sa.UniqueConstraint("phone", name="uq_sys_user_phone"),
        sa.UniqueConstraint("username_key", name="uq_sys_user_username_key"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("sys_user", schema=None) as batch_op:
        batch_op.create_index(
            "ix_sys_user_role_status", ["role_id", "status", "user_id"], unique=False
        )

    op.create_table(
        "t_action",
        sa.Column("action_id", sa.Integer(), nullable=False),
        sa.Column("action_name", sa.String(length=64), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("action_difficulty", sa.Integer(), nullable=True),
        sa.Column("action_image_url", sa.String(length=255), nullable=True),
        sa.Column("action_steps", sa.Text(), nullable=True),
        sa.Column("attention_points", sa.Text(), nullable=True),
        sa.Column("applicable_equipment", sa.String(length=255), nullable=True),
        sa.Column("applicable_store_type", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            (
                "action_difficulty IS NULL OR (typeof(action_difficulty) = 'integer' AND "
                "action_difficulty IN (1, 2, 3))"
            ),
            name=op.f("ck_t_action_action_difficulty_value"),
        ),
        sa.CheckConstraint(
            (
                "action_image_url IS NULL OR (typeof(action_image_url) = 'text' AND "
                "length(action_image_url) BETWEEN 1 AND 255 AND instr(action_image_url, "
                "char(0)) = 0 AND length(trim(action_image_url)) >= 1)"
            ),
            name=op.f("ck_t_action_action_image_url_length"),
        ),
        sa.CheckConstraint(
            (
                "action_steps IS NULL OR (typeof(action_steps) = 'text' AND "
                "length(action_steps) BETWEEN 1 AND 20000 AND instr(action_steps, char(0)) = "
                "0 AND length(trim(action_steps)) >= 1 AND length(CAST(action_steps AS BLOB))"
                " <= 65535)"
            ),
            name=op.f("ck_t_action_action_steps_length"),
        ),
        sa.CheckConstraint(
            (
                "applicable_equipment IS NULL OR (typeof(applicable_equipment) = 'text' AND "
                "length(applicable_equipment) BETWEEN 1 AND 255 AND "
                "instr(applicable_equipment, char(0)) = 0 AND "
                "length(trim(applicable_equipment)) >= 1)"
            ),
            name=op.f("ck_t_action_applicable_equipment_length"),
        ),
        sa.CheckConstraint(
            (
                "applicable_store_type IS NULL OR (typeof(applicable_store_type) = 'integer' "
                "AND applicable_store_type IN (1, 2, 3))"
            ),
            name=op.f("ck_t_action_applicable_store_type_value"),
        ),
        sa.CheckConstraint(
            (
                "attention_points IS NULL OR (typeof(attention_points) = 'text' AND "
                "length(attention_points) BETWEEN 1 AND 20000 AND instr(attention_points, "
                "char(0)) = 0 AND length(trim(attention_points)) >= 1 AND "
                "length(CAST(attention_points AS BLOB)) <= 65535)"
            ),
            name=op.f("ck_t_action_attention_points_length"),
        ),
        sa.CheckConstraint(
            "typeof(action_id) = 'integer' AND action_id >= 1",
            name=op.f("ck_t_action_action_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(action_name) = 'text' AND length(action_name) BETWEEN 1 AND 64 AND "
                "instr(action_name, char(0)) = 0 AND length(trim(action_name)) >= 1"
            ),
            name=op.f("ck_t_action_action_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(category_id) = 'integer' AND category_id >= 1",
            name=op.f("ck_t_action_category_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["t_action_category.category_id"],
            name=op.f("fk_t_action_category_id_t_action_category"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("action_id", name=op.f("pk_t_action")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_action", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_action_difficulty_page", ["action_difficulty", "action_id"], unique=False
        )
        batch_op.create_index(
            "ix_t_action_filter", ["category_id", "action_difficulty", "action_id"], unique=False
        )

    op.create_table(
        "t_course",
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("course_name", sa.String(length=64), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("course_difficulty", sa.Integer(), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("max_participants", sa.Integer(), nullable=True),
        sa.Column("schedule_info", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            (
                "course_difficulty IS NULL OR (typeof(course_difficulty) = 'integer' AND "
                "course_difficulty IN (1, 2, 3))"
            ),
            name=op.f("ck_t_course_course_difficulty_value"),
        ),
        sa.CheckConstraint(
            (
                "description IS NULL OR (typeof(description) = 'text' AND length(description)"
                " BETWEEN 1 AND 20000 AND instr(description, char(0)) = 0 AND "
                "length(trim(description)) >= 1 AND length(CAST(description AS BLOB)) <= "
                "65535)"
            ),
            name=op.f("ck_t_course_description_length"),
        ),
        sa.CheckConstraint(
            (
                "duration_minutes IS NULL OR (typeof(duration_minutes) = 'integer' AND "
                "duration_minutes >= 1 AND duration_minutes <= 10000)"
            ),
            name=op.f("ck_t_course_duration_minutes_value"),
        ),
        sa.CheckConstraint(
            (
                "max_participants IS NULL OR (typeof(max_participants) = 'integer' AND "
                "max_participants >= 1 AND max_participants <= 10000)"
            ),
            name=op.f("ck_t_course_max_participants_value"),
        ),
        sa.CheckConstraint(
            (
                "schedule_info IS NULL OR (typeof(schedule_info) = 'text' AND "
                "length(schedule_info) BETWEEN 1 AND 20000 AND instr(schedule_info, char(0)) "
                "= 0 AND length(trim(schedule_info)) >= 1 AND length(CAST(schedule_info AS "
                "BLOB)) <= 65535)"
            ),
            name=op.f("ck_t_course_schedule_info_length"),
        ),
        sa.CheckConstraint(
            "typeof(category_id) = 'integer' AND category_id >= 1",
            name=op.f("ck_t_course_category_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(course_id) = 'integer' AND course_id >= 1",
            name=op.f("ck_t_course_course_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(course_name) = 'text' AND length(course_name) BETWEEN 1 AND 64 AND "
                "instr(course_name, char(0)) = 0 AND length(trim(course_name)) >= 1"
            ),
            name=op.f("ck_t_course_course_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)", name=op.f("ck_t_course_status_value")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["t_course_category.category_id"],
            name=op.f("fk_t_course_category_id_t_course_category"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("course_id", name=op.f("pk_t_course")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_course", schema=None) as batch_op:
        batch_op.create_index("ix_t_course_category", ["category_id", "course_id"], unique=False)
        batch_op.create_index(
            "ix_t_course_filter",
            ["status", "category_id", "course_difficulty", "course_id"],
            unique=False,
        )
        batch_op.create_index("ix_t_course_public_page", ["status", "course_id"], unique=False)

    op.create_table(
        "t_store",
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("store_name", sa.String(length=64), nullable=False),
        sa.Column("store_type", sa.Integer(), nullable=False),
        sa.Column("province_id", sa.Integer(), nullable=False),
        sa.Column("province_name", sa.String(length=64), nullable=True),
        sa.Column("city", sa.String(length=64), nullable=True),
        sa.Column("district", sa.String(length=64), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("store_phone", sa.String(length=20), nullable=True),
        sa.Column("store_image_url", sa.String(length=255), nullable=True),
        sa.Column("store_introduction", sa.Text(), nullable=True),
        sa.Column("business_hours", sa.String(length=64), nullable=True),
        sa.Column("is_operating", sa.Integer(), server_default="1", nullable=False),
        sa.Column("store_lng_x1e6", sa.Integer(), nullable=True),
        sa.Column("store_lat_x1e6", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            (
                "address IS NULL OR (typeof(address) = 'text' AND length(address) BETWEEN 1 "
                "AND 255 AND instr(address, char(0)) = 0 AND length(trim(address)) >= 1)"
            ),
            name=op.f("ck_t_store_address_length"),
        ),
        sa.CheckConstraint(
            (
                "business_hours IS NULL OR (typeof(business_hours) = 'text' AND "
                "length(business_hours) BETWEEN 1 AND 64 AND instr(business_hours, char(0)) ="
                " 0 AND length(trim(business_hours)) >= 1)"
            ),
            name=op.f("ck_t_store_business_hours_length"),
        ),
        sa.CheckConstraint(
            (
                "city IS NULL OR (typeof(city) = 'text' AND length(city) BETWEEN 1 AND 64 AND"
                " instr(city, char(0)) = 0 AND length(trim(city)) >= 1)"
            ),
            name=op.f("ck_t_store_city_length"),
        ),
        sa.CheckConstraint(
            (
                "district IS NULL OR (typeof(district) = 'text' AND length(district) BETWEEN "
                "1 AND 64 AND instr(district, char(0)) = 0 AND length(trim(district)) >= 1)"
            ),
            name=op.f("ck_t_store_district_length"),
        ),
        sa.CheckConstraint(
            (
                "province_name IS NULL OR (typeof(province_name) = 'text' AND "
                "length(province_name) BETWEEN 1 AND 64 AND instr(province_name, char(0)) = 0"
                " AND length(trim(province_name)) >= 1)"
            ),
            name=op.f("ck_t_store_province_name_length"),
        ),
        sa.CheckConstraint(
            (
                "store_image_url IS NULL OR (typeof(store_image_url) = 'text' AND "
                "length(store_image_url) BETWEEN 1 AND 255 AND instr(store_image_url, "
                "char(0)) = 0 AND length(trim(store_image_url)) >= 1)"
            ),
            name=op.f("ck_t_store_store_image_url_length"),
        ),
        sa.CheckConstraint(
            (
                "store_introduction IS NULL OR (typeof(store_introduction) = 'text' AND "
                "length(store_introduction) BETWEEN 1 AND 20000 AND instr(store_introduction,"
                " char(0)) = 0 AND length(trim(store_introduction)) >= 1 AND "
                "length(CAST(store_introduction AS BLOB)) <= 65535)"
            ),
            name=op.f("ck_t_store_store_introduction_length"),
        ),
        sa.CheckConstraint(
            (
                "store_lat_x1e6 IS NULL OR (typeof(store_lat_x1e6) = 'integer' AND "
                "store_lat_x1e6 >= -90000000 AND store_lat_x1e6 <= 90000000)"
            ),
            name=op.f("ck_t_store_store_lat_x1e6_value"),
        ),
        sa.CheckConstraint(
            (
                "store_lng_x1e6 IS NULL OR (typeof(store_lng_x1e6) = 'integer' AND "
                "store_lng_x1e6 >= -180000000 AND store_lng_x1e6 <= 180000000)"
            ),
            name=op.f("ck_t_store_store_lng_x1e6_value"),
        ),
        sa.CheckConstraint(
            (
                "store_phone IS NULL OR (typeof(store_phone) = 'text' AND length(store_phone)"
                " BETWEEN 1 AND 20 AND instr(store_phone, char(0)) = 0 AND "
                "length(trim(store_phone)) >= 1)"
            ),
            name=op.f("ck_t_store_store_phone_length"),
        ),
        sa.CheckConstraint(
            "typeof(is_operating) = 'integer' AND is_operating IN (0, 1)",
            name=op.f("ck_t_store_is_operating_value"),
        ),
        sa.CheckConstraint(
            "typeof(province_id) = 'integer' AND province_id >= 1",
            name=op.f("ck_t_store_province_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(store_id) = 'integer' AND store_id >= 1", name=op.f("ck_t_store_store_id_value")
        ),
        sa.CheckConstraint(
            (
                "typeof(store_name) = 'text' AND length(store_name) BETWEEN 1 AND 64 AND "
                "instr(store_name, char(0)) = 0 AND length(trim(store_name)) >= 1"
            ),
            name=op.f("ck_t_store_store_name_length"),
        ),
        sa.CheckConstraint(
            "typeof(store_type) = 'integer' AND store_type IN (1, 2)",
            name=op.f("ck_t_store_store_type_value"),
        ),
        sa.CheckConstraint(
            "(store_lng_x1e6 IS NULL) = (store_lat_x1e6 IS NULL)",
            name=op.f("ck_t_store_coordinate_pair"),
        ),
        sa.ForeignKeyConstraint(
            ["province_id"],
            ["t_store_province.province_id"],
            name=op.f("fk_t_store_province_id_t_store_province"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("store_id", name=op.f("pk_t_store")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_store", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_store_province_type", ["province_id", "store_type", "store_id"], unique=False
        )
        batch_op.create_index("ix_t_store_public_page", ["is_operating", "store_id"], unique=False)
        batch_op.create_index("ix_t_store_type_page", ["store_type", "store_id"], unique=False)

    op.create_table(
        "sys_user_profile",
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=True),
        sa.Column("gender", sa.Integer(), nullable=True),
        sa.Column("birthday", sa.Date(), nullable=True),
        sa.Column("height_cm_x100", sa.Integer(), nullable=True),
        sa.Column("weight_kg_x100", sa.Integer(), nullable=True),
        sa.Column("avatar_url", sa.String(length=255), nullable=True),
        sa.Column("intro", sa.Text(), nullable=True),
        sa.Column("create_time", sa.DateTime(), nullable=True),
        sa.Column("join_time", sa.DateTime(), nullable=True),
        sa.Column("expire_date", sa.Date(), nullable=True),
        sa.CheckConstraint(
            (
                "avatar_url IS NULL OR (typeof(avatar_url) = 'text' AND length(avatar_url) "
                "BETWEEN 1 AND 255 AND instr(avatar_url, char(0)) = 0 AND "
                "length(trim(avatar_url)) >= 1)"
            ),
            name=op.f("ck_sys_user_profile_avatar_url_length"),
        ),
        sa.CheckConstraint(
            (
                "birthday IS NULL OR (typeof(birthday) = 'text' AND length(birthday) = 10 AND"
                " instr(birthday, char(0)) = 0 AND substr(birthday, 1, 4) BETWEEN '0001' AND "
                "'9999' AND date(birthday, '+0 days') IS NOT NULL AND date(birthday, '+0 "
                "days') = birthday)"
            ),
            name=op.f("ck_sys_user_profile_birthday_date"),
        ),
        sa.CheckConstraint(
            (
                "create_time IS NULL OR (typeof(create_time) = 'text' AND length(create_time)"
                " = 26 AND instr(create_time, char(0)) = 0 AND substr(create_time, 1, 4) "
                "BETWEEN '0001' AND '9999' AND substr(create_time, 12, 2) BETWEEN '00' AND "
                "'23' AND strftime('%Y-%m-%d %H:%M:%S', substr(create_time, 1, 19)) IS NOT "
                "NULL AND substr(create_time, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', "
                "substr(create_time, 1, 19)) AND date(substr(create_time, 1, 10), '+0 days') "
                "= substr(create_time, 1, 10) AND substr(create_time, 20, 1) = '.' AND "
                "substr(create_time, 21) NOT GLOB '*[^0-9]*')"
            ),
            name=op.f("ck_sys_user_profile_create_time_datetime"),
        ),
        sa.CheckConstraint(
            (
                "expire_date IS NULL OR (typeof(expire_date) = 'text' AND length(expire_date)"
                " = 10 AND instr(expire_date, char(0)) = 0 AND substr(expire_date, 1, 4) "
                "BETWEEN '0001' AND '9999' AND date(expire_date, '+0 days') IS NOT NULL AND "
                "date(expire_date, '+0 days') = expire_date)"
            ),
            name=op.f("ck_sys_user_profile_expire_date_date"),
        ),
        sa.CheckConstraint(
            "gender IS NULL OR (typeof(gender) = 'integer' AND gender IN (0, 1, 2))",
            name=op.f("ck_sys_user_profile_gender_value"),
        ),
        sa.CheckConstraint(
            (
                "height_cm_x100 IS NULL OR (typeof(height_cm_x100) = 'integer' AND "
                "height_cm_x100 >= 1 AND height_cm_x100 <= 30000)"
            ),
            name=op.f("ck_sys_user_profile_height_cm_x100_value"),
        ),
        sa.CheckConstraint(
            (
                "intro IS NULL OR (typeof(intro) = 'text' AND length(intro) BETWEEN 1 AND "
                "20000 AND instr(intro, char(0)) = 0 AND length(trim(intro)) >= 1 AND "
                "length(CAST(intro AS BLOB)) <= 65535)"
            ),
            name=op.f("ck_sys_user_profile_intro_length"),
        ),
        sa.CheckConstraint(
            (
                "join_time IS NULL OR (typeof(join_time) = 'text' AND length(join_time) = 26 "
                "AND instr(join_time, char(0)) = 0 AND substr(join_time, 1, 4) BETWEEN '0001'"
                " AND '9999' AND substr(join_time, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(join_time, 1, 19)) IS NOT NULL AND "
                "substr(join_time, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(join_time, "
                "1, 19)) AND date(substr(join_time, 1, 10), '+0 days') = substr(join_time, 1,"
                " 10) AND substr(join_time, 20, 1) = '.' AND substr(join_time, 21) NOT GLOB "
                "'*[^0-9]*')"
            ),
            name=op.f("ck_sys_user_profile_join_time_datetime"),
        ),
        sa.CheckConstraint(
            "level IS NULL OR (typeof(level) = 'integer' AND level >= 0 AND level <= 99)",
            name=op.f("ck_sys_user_profile_level_value"),
        ),
        sa.CheckConstraint(
            "typeof(profile_id) = 'integer' AND profile_id >= 1",
            name=op.f("ck_sys_user_profile_profile_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_sys_user_profile_user_id_value"),
        ),
        sa.CheckConstraint(
            (
                "weight_kg_x100 IS NULL OR (typeof(weight_kg_x100) = 'integer' AND "
                "weight_kg_x100 >= 1 AND weight_kg_x100 <= 99999)"
            ),
            name=op.f("ck_sys_user_profile_weight_kg_x100_value"),
        ),
        sa.CheckConstraint(
            "expire_date IS NULL OR join_time IS NULL OR expire_date >= substr(join_time, 1, 10)",
            name=op.f("ck_sys_user_profile_membership_date_order"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_sys_user_profile_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("profile_id", name=op.f("pk_sys_user_profile")),
        sa.UniqueConstraint("user_id", name="uq_sys_user_profile_user"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "t_forum_post",
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("like_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("comment_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "typeof(comment_count) = 'integer' AND comment_count >= 0",
            name=op.f("ck_t_forum_post_comment_count_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(content) = 'text' AND length(content) BETWEEN 1 AND 20000 AND "
                "instr(content, char(0)) = 0 AND length(trim(content)) >= 1 AND "
                "length(CAST(content AS BLOB)) <= 65535"
            ),
            name=op.f("ck_t_forum_post_content_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_forum_post_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(like_count) = 'integer' AND like_count >= 0",
            name=op.f("ck_t_forum_post_like_count_value"),
        ),
        sa.CheckConstraint(
            "typeof(post_id) = 'integer' AND post_id >= 1",
            name=op.f("ck_t_forum_post_post_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)",
            name=op.f("ck_t_forum_post_status_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(title) = 'text' AND length(title) BETWEEN 1 AND 255 AND instr(title, "
                "char(0)) = 0 AND length(trim(title)) >= 1"
            ),
            name=op.f("ck_t_forum_post_title_length"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_t_forum_post_user_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_t_forum_post_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("post_id", name=op.f("pk_t_forum_post")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_forum_post", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_forum_post_public_page", ["status", "created_at", "post_id"], unique=False
        )
        batch_op.create_index(
            "ix_t_forum_post_user_page", ["user_id", "created_at", "post_id"], unique=False
        )

    op.create_table(
        "t_store_course_schedule",
        sa.Column("schedule_id", sa.Integer(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("coach_id", sa.Integer(), nullable=True),
        sa.Column("course_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.DateTime(), nullable=False),
        sa.Column("end_time", sa.DateTime(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("classroom_name", sa.String(length=64), nullable=True),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            (
                "classroom_name IS NULL OR (typeof(classroom_name) = 'text' AND "
                "length(classroom_name) BETWEEN 1 AND 64 AND instr(classroom_name, char(0)) ="
                " 0 AND length(trim(classroom_name)) >= 1)"
            ),
            name=op.f("ck_t_store_course_schedule_classroom_name_length"),
        ),
        sa.CheckConstraint(
            "coach_id IS NULL OR (typeof(coach_id) = 'integer' AND coach_id >= 1)",
            name=op.f("ck_t_store_course_schedule_coach_id_value"),
        ),
        sa.CheckConstraint(
            (
                "end_time > start_time AND substr(end_time, 20) = '.000000' AND "
                "datetime(start_time, '+' || duration_minutes || ' minutes') IS NOT NULL AND "
                "datetime(end_time) = datetime(start_time, '+' || duration_minutes || ' "
                "minutes')"
            ),
            name=op.f("ck_t_store_course_schedule_duration_snapshot_matches"),
        ),
        sa.CheckConstraint(
            (
                "substr(start_time, 12, 8) IN ('08:00:00', '10:00:00', '14:00:00', "
                "'16:00:00', '20:00:00') AND substr(start_time, 20) = '.000000'"
            ),
            name=op.f("ck_t_store_course_schedule_allowed_start_slot"),
        ),
        sa.CheckConstraint(
            (
                "typeof(course_date) = 'text' AND length(course_date) = 10 AND "
                "instr(course_date, char(0)) = 0 AND substr(course_date, 1, 4) BETWEEN '0001'"
                " AND '9999' AND date(course_date, '+0 days') IS NOT NULL AND "
                "date(course_date, '+0 days') = course_date"
            ),
            name=op.f("ck_t_store_course_schedule_course_date_date"),
        ),
        sa.CheckConstraint(
            "typeof(course_id) = 'integer' AND course_id >= 1",
            name=op.f("ck_t_store_course_schedule_course_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_store_course_schedule_created_at_datetime"),
        ),
        sa.CheckConstraint(
            (
                "typeof(duration_minutes) = 'integer' AND duration_minutes >= 1 AND "
                "duration_minutes <= 10000"
            ),
            name=op.f("ck_t_store_course_schedule_duration_minutes_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(end_time) = 'text' AND length(end_time) = 26 AND instr(end_time, "
                "char(0)) = 0 AND substr(end_time, 1, 4) BETWEEN '0001' AND '9999' AND "
                "substr(end_time, 12, 2) BETWEEN '00' AND '23' AND strftime('%Y-%m-%d "
                "%H:%M:%S', substr(end_time, 1, 19)) IS NOT NULL AND substr(end_time, 1, 19) "
                "= strftime('%Y-%m-%d %H:%M:%S', substr(end_time, 1, 19)) AND "
                "date(substr(end_time, 1, 10), '+0 days') = substr(end_time, 1, 10) AND "
                "substr(end_time, 20, 1) = '.' AND substr(end_time, 21) NOT GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_store_course_schedule_end_time_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(schedule_id) = 'integer' AND schedule_id >= 1",
            name=op.f("ck_t_store_course_schedule_schedule_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(start_time) = 'text' AND length(start_time) = 26 AND "
                "instr(start_time, char(0)) = 0 AND substr(start_time, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(start_time, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(start_time, 1, 19)) IS NOT NULL AND "
                "substr(start_time, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(start_time,"
                " 1, 19)) AND date(substr(start_time, 1, 10), '+0 days') = substr(start_time,"
                " 1, 10) AND substr(start_time, 20, 1) = '.' AND substr(start_time, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_store_course_schedule_start_time_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)",
            name=op.f("ck_t_store_course_schedule_status_value"),
        ),
        sa.CheckConstraint(
            "typeof(store_id) = 'integer' AND store_id >= 1",
            name=op.f("ck_t_store_course_schedule_store_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(updated_at) = 'text' AND length(updated_at) = 26 AND "
                "instr(updated_at, char(0)) = 0 AND substr(updated_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(updated_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(updated_at, 1, 19)) IS NOT NULL AND "
                "substr(updated_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(updated_at,"
                " 1, 19)) AND date(substr(updated_at, 1, 10), '+0 days') = substr(updated_at,"
                " 1, 10) AND substr(updated_at, 20, 1) = '.' AND substr(updated_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_store_course_schedule_updated_at_datetime"),
        ),
        sa.CheckConstraint(
            "course_date = substr(start_time, 1, 10)",
            name=op.f("ck_t_store_course_schedule_start_date_matches"),
        ),
        sa.ForeignKeyConstraint(
            ["coach_id"],
            ["sys_user.user_id"],
            name=op.f("fk_t_store_course_schedule_coach_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["t_course.course_id"],
            name=op.f("fk_t_store_course_schedule_course_id_t_course"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["store_id"],
            ["t_store.store_id"],
            name=op.f("fk_t_store_course_schedule_store_id_t_store"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("schedule_id", name=op.f("pk_t_store_course_schedule")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_store_course_schedule", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_store_course_schedule_coach_conflict",
            ["coach_id", "status", "start_time", "end_time"],
            unique=False,
        )
        batch_op.create_index(
            "ix_t_store_course_schedule_course_time",
            ["course_id", "status", "start_time"],
            unique=False,
        )
        batch_op.create_index(
            "ix_t_store_course_schedule_room_conflict",
            ["store_id", "classroom_name", "status", "start_time", "end_time"],
            unique=False,
        )
        batch_op.create_index(
            "ix_t_store_course_schedule_store_date",
            ["store_id", "course_date", "start_time", "schedule_id"],
            unique=False,
        )
        batch_op.create_index(
            "uq_t_store_course_schedule_active_start",
            ["store_id", "course_id", "start_time"],
            unique=True,
            sqlite_where=sa.text("status = 1"),
        )

    op.create_table(
        "y_user_action_favorite",
        sa.Column("favorite_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("action_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "typeof(action_id) = 'integer' AND action_id >= 1",
            name=op.f("ck_y_user_action_favorite_action_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_y_user_action_favorite_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(favorite_id) = 'integer' AND favorite_id >= 1",
            name=op.f("ck_y_user_action_favorite_favorite_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_y_user_action_favorite_user_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["action_id"],
            ["t_action.action_id"],
            name=op.f("fk_y_user_action_favorite_action_id_t_action"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_y_user_action_favorite_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("favorite_id", name=op.f("pk_y_user_action_favorite")),
        sa.UniqueConstraint("user_id", "action_id", name="uq_y_user_action_favorite_pair"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("y_user_action_favorite", schema=None) as batch_op:
        batch_op.create_index("ix_y_user_action_favorite_action", ["action_id"], unique=False)
        batch_op.create_index(
            "ix_y_user_action_favorite_page", ["user_id", "created_at", "favorite_id"], unique=False
        )

    op.create_table(
        "y_user_course_favorite",
        sa.Column("favorite_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "typeof(course_id) = 'integer' AND course_id >= 1",
            name=op.f("ck_y_user_course_favorite_course_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_y_user_course_favorite_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(favorite_id) = 'integer' AND favorite_id >= 1",
            name=op.f("ck_y_user_course_favorite_favorite_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_y_user_course_favorite_user_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["t_course.course_id"],
            name=op.f("fk_y_user_course_favorite_course_id_t_course"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_y_user_course_favorite_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("favorite_id", name=op.f("pk_y_user_course_favorite")),
        sa.UniqueConstraint("user_id", "course_id", name="uq_y_user_course_favorite_pair"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("y_user_course_favorite", schema=None) as batch_op:
        batch_op.create_index("ix_y_user_course_favorite_course", ["course_id"], unique=False)
        batch_op.create_index(
            "ix_y_user_course_favorite_page", ["user_id", "created_at", "favorite_id"], unique=False
        )

    op.create_table(
        "y_user_store",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "store_id IS NULL OR (typeof(store_id) = 'integer' AND store_id >= 1)",
            name=op.f("ck_y_user_store_store_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_y_user_store_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(id) = 'integer' AND id >= 1", name=op.f("ck_y_user_store_id_value")
        ),
        sa.CheckConstraint(
            "typeof(role_id) = 'integer' AND role_id IN (1, 2, 3, 4)",
            name=op.f("ck_y_user_store_role_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_y_user_store_user_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["sys_role.id"],
            name=op.f("fk_y_user_store_role_id_sys_role"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["store_id"],
            ["t_store.store_id"],
            name=op.f("fk_y_user_store_store_id_t_store"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_y_user_store_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_y_user_store")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("y_user_store", schema=None) as batch_op:
        batch_op.create_index("ix_y_user_store_role", ["role_id"], unique=False)
        batch_op.create_index(
            "ix_y_user_store_store_latest", ["store_id", "user_id", "id"], unique=False
        )
        batch_op.create_index("ix_y_user_store_user_latest", ["user_id", "id"], unique=False)

    op.create_table(
        "t_forum_comment",
        sa.Column("comment_id", sa.Integer(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "parent_id IS NULL OR (typeof(parent_id) = 'integer' AND parent_id >= 1)",
            name=op.f("ck_t_forum_comment_parent_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(comment_id) = 'integer' AND comment_id >= 1",
            name=op.f("ck_t_forum_comment_comment_id_value"),
        ),
        sa.CheckConstraint(
            (
                "typeof(content) = 'text' AND length(content) BETWEEN 1 AND 20000 AND "
                "instr(content, char(0)) = 0 AND length(trim(content)) >= 1 AND "
                "length(CAST(content AS BLOB)) <= 65535"
            ),
            name=op.f("ck_t_forum_comment_content_length"),
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_forum_comment_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(post_id) = 'integer' AND post_id >= 1",
            name=op.f("ck_t_forum_comment_post_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(status) = 'integer' AND status IN (0, 1)",
            name=op.f("ck_t_forum_comment_status_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_t_forum_comment_user_id_value"),
        ),
        sa.CheckConstraint(
            "parent_id IS NULL OR parent_id <> comment_id",
            name=op.f("ck_t_forum_comment_parent_not_self"),
        ),
        sa.ForeignKeyConstraint(
            ["post_id", "parent_id"],
            ["t_forum_comment.post_id", "t_forum_comment.comment_id"],
            name="fk_t_forum_comment_same_post_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["t_forum_post.post_id"],
            name=op.f("fk_t_forum_comment_post_id_t_forum_post"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_t_forum_comment_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("comment_id", name=op.f("pk_t_forum_comment")),
        sa.UniqueConstraint("post_id", "comment_id", name="uq_t_forum_comment_post_comment"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_forum_comment", schema=None) as batch_op:
        batch_op.create_index("ix_t_forum_comment_parent", ["post_id", "parent_id"], unique=False)
        batch_op.create_index(
            "ix_t_forum_comment_post_page",
            ["post_id", "status", "created_at", "comment_id"],
            unique=False,
        )
        batch_op.create_index(
            "ix_t_forum_comment_user_page", ["user_id", "created_at", "comment_id"], unique=False
        )

    op.create_table(
        "t_forum_like",
        sa.Column("like_id", sa.Integer(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"),
            nullable=False,
        ),
        sa.CheckConstraint(
            (
                "typeof(created_at) = 'text' AND length(created_at) = 26 AND "
                "instr(created_at, char(0)) = 0 AND substr(created_at, 1, 4) BETWEEN '0001' "
                "AND '9999' AND substr(created_at, 12, 2) BETWEEN '00' AND '23' AND "
                "strftime('%Y-%m-%d %H:%M:%S', substr(created_at, 1, 19)) IS NOT NULL AND "
                "substr(created_at, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr(created_at,"
                " 1, 19)) AND date(substr(created_at, 1, 10), '+0 days') = substr(created_at,"
                " 1, 10) AND substr(created_at, 20, 1) = '.' AND substr(created_at, 21) NOT "
                "GLOB '*[^0-9]*'"
            ),
            name=op.f("ck_t_forum_like_created_at_datetime"),
        ),
        sa.CheckConstraint(
            "typeof(like_id) = 'integer' AND like_id >= 1",
            name=op.f("ck_t_forum_like_like_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(post_id) = 'integer' AND post_id >= 1",
            name=op.f("ck_t_forum_like_post_id_value"),
        ),
        sa.CheckConstraint(
            "typeof(user_id) = 'integer' AND user_id >= 1",
            name=op.f("ck_t_forum_like_user_id_value"),
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["t_forum_post.post_id"],
            name=op.f("fk_t_forum_like_post_id_t_forum_post"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["sys_user.user_id"],
            name=op.f("fk_t_forum_like_user_id_sys_user"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("like_id", name=op.f("pk_t_forum_like")),
        sa.UniqueConstraint("post_id", "user_id", name="uq_t_forum_like_post_user"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("t_forum_like", schema=None) as batch_op:
        batch_op.create_index(
            "ix_t_forum_like_post_page", ["post_id", "created_at", "like_id"], unique=False
        )
        batch_op.create_index(
            "ix_t_forum_like_user_page", ["user_id", "created_at", "like_id"], unique=False
        )


def downgrade() -> None:
    # 固定本版本的表、约束与索引；不得导入当前模型重建历史。
    with op.batch_alter_table("t_forum_like", schema=None) as batch_op:
        batch_op.drop_index("ix_t_forum_like_user_page")
        batch_op.drop_index("ix_t_forum_like_post_page")

    op.drop_table("t_forum_like")
    # 本降级会删除全部业务表；先解除同表回复边，避免 DROP 的隐式删除触发 RESTRICT。
    # 与其余 DDL 同事务执行，外键保持开启；失败时回复关系也一并回滚。
    op.execute(sa.text("UPDATE t_forum_comment SET parent_id = NULL WHERE parent_id IS NOT NULL"))
    with op.batch_alter_table("t_forum_comment", schema=None) as batch_op:
        batch_op.drop_index("ix_t_forum_comment_user_page")
        batch_op.drop_index("ix_t_forum_comment_post_page")
        batch_op.drop_index("ix_t_forum_comment_parent")

    op.drop_table("t_forum_comment")
    with op.batch_alter_table("y_user_store", schema=None) as batch_op:
        batch_op.drop_index("ix_y_user_store_user_latest")
        batch_op.drop_index("ix_y_user_store_store_latest")
        batch_op.drop_index("ix_y_user_store_role")

    op.drop_table("y_user_store")
    with op.batch_alter_table("y_user_course_favorite", schema=None) as batch_op:
        batch_op.drop_index("ix_y_user_course_favorite_page")
        batch_op.drop_index("ix_y_user_course_favorite_course")

    op.drop_table("y_user_course_favorite")
    with op.batch_alter_table("y_user_action_favorite", schema=None) as batch_op:
        batch_op.drop_index("ix_y_user_action_favorite_page")
        batch_op.drop_index("ix_y_user_action_favorite_action")

    op.drop_table("y_user_action_favorite")
    with op.batch_alter_table("t_store_course_schedule", schema=None) as batch_op:
        batch_op.drop_index(
            "uq_t_store_course_schedule_active_start", sqlite_where=sa.text("status = 1")
        )
        batch_op.drop_index("ix_t_store_course_schedule_store_date")
        batch_op.drop_index("ix_t_store_course_schedule_room_conflict")
        batch_op.drop_index("ix_t_store_course_schedule_course_time")
        batch_op.drop_index("ix_t_store_course_schedule_coach_conflict")

    op.drop_table("t_store_course_schedule")
    with op.batch_alter_table("t_forum_post", schema=None) as batch_op:
        batch_op.drop_index("ix_t_forum_post_user_page")
        batch_op.drop_index("ix_t_forum_post_public_page")

    op.drop_table("t_forum_post")
    op.drop_table("sys_user_profile")
    with op.batch_alter_table("t_store", schema=None) as batch_op:
        batch_op.drop_index("ix_t_store_type_page")
        batch_op.drop_index("ix_t_store_public_page")
        batch_op.drop_index("ix_t_store_province_type")

    op.drop_table("t_store")
    with op.batch_alter_table("t_course", schema=None) as batch_op:
        batch_op.drop_index("ix_t_course_public_page")
        batch_op.drop_index("ix_t_course_filter")
        batch_op.drop_index("ix_t_course_category")

    op.drop_table("t_course")
    with op.batch_alter_table("t_action", schema=None) as batch_op:
        batch_op.drop_index("ix_t_action_filter")
        batch_op.drop_index("ix_t_action_difficulty_page")

    op.drop_table("t_action")
    with op.batch_alter_table("sys_user", schema=None) as batch_op:
        batch_op.drop_index("ix_sys_user_role_status")

    op.drop_table("sys_user")
    with op.batch_alter_table("sys_role_permission", schema=None) as batch_op:
        batch_op.drop_index("ix_sys_role_permission_permission")

    op.drop_table("sys_role_permission")
    op.drop_table("t_store_province")
    with op.batch_alter_table("t_slogan_info", schema=None) as batch_op:
        batch_op.drop_index("ix_t_slogan_info_public_page")

    op.drop_table("t_slogan_info")
    with op.batch_alter_table("t_course_category", schema=None) as batch_op:
        batch_op.drop_index("ix_t_course_category_public")

    op.drop_table("t_course_category")
    with op.batch_alter_table("t_activity_event", schema=None) as batch_op:
        batch_op.drop_index("ix_t_activity_event_page")

    op.drop_table("t_activity_event")
    op.drop_table("t_action_category")
    with op.batch_alter_table("sys_token_revocation", schema=None) as batch_op:
        batch_op.drop_index("ix_sys_token_revocation_expiry")

    op.drop_table("sys_token_revocation")
    op.drop_table("sys_role")
    op.drop_table("sys_permission")
