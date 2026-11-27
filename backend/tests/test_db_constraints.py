"""绕过 ORM 校验，在真实迁移文件库中检验完整性边界。"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal, localcontext

import pytest
from sqlalchemy import Connection, Engine, inspect, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.models import ActivityEvent, Province, Store, TokenRevocation, User, UserProfile


def insert_row(connection: Connection, table: str, **values: object) -> None:
    columns = ", ".join(f'"{name}"' for name in values)
    placeholders = ", ".join(f":{name}" for name in values)
    connection.execute(text(f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders})'), values)


@pytest.fixture(scope="module")
def constraint_engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    path = tmp_path_factory.mktemp("真实约束库") / "constraints.db"
    migrate_database(path)
    engine = create_sqlite_engine(path)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def connection(constraint_engine: Engine) -> Iterator[Connection]:
    with constraint_engine.connect() as connection:
        transaction = connection.begin()
        for role_id, code in enumerate(("ADMIN", "MANAGER", "USER", "COACH"), 1):
            insert_row(connection, "sys_role", id=role_id, role_code=code, role_name=code)
        insert_row(
            connection,
            "sys_permission",
            id=1,
            permission_code="synthetic:read",
            permission_name="合成权限",
        )
        insert_row(connection, "sys_role_permission", id=1, role_id=3, permission_id=1)
        for user_id, role_id in ((1, 3), (2, 4)):
            insert_row(
                connection,
                "sys_user",
                user_id=user_id,
                role_id=role_id,
                username=f"合成用户{user_id}",
                username_key=f"合成用户{user_id}",
                password="合成不可登录占位散列",
            )
        insert_row(connection, "sys_user_profile", profile_id=1, user_id=1)
        insert_row(
            connection,
            "t_store_province",
            province_id=1,
            province_name="合成省份",
            center_lng_x1e6=0,
            center_lat_x1e6=0,
        )
        insert_row(
            connection,
            "t_store",
            store_id=1,
            store_name="合成门店",
            store_type=1,
            province_id=1,
            store_lng_x1e6=0,
            store_lat_x1e6=0,
        )
        insert_row(connection, "t_action_category", category_id=1, category_name="合成动作分类")
        insert_row(
            connection,
            "t_action",
            action_id=1,
            action_name="合成动作",
            category_id=1,
            action_difficulty=1,
        )
        insert_row(connection, "t_course_category", category_id=1, category_name="合成课程分类")
        insert_row(
            connection,
            "t_course",
            course_id=1,
            course_name="合成课程",
            category_id=1,
            course_difficulty=1,
            duration_minutes=60,
        )
        insert_row(
            connection,
            "t_slogan_info",
            slogan_id=1,
            slogan_name="合成标语",
            slogan_content="测试内容",
        )
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("sys_user", "username", ""),
        ("sys_user", "username", " 有空格 "),
        ("sys_user", "username", "名" * 65),
        ("sys_user", "username_key", " "),
        ("sys_user", "password", ""),
        ("sys_user", "phone", ""),
        ("sys_user", "phone", "12345678901"),
        ("sys_user", "phone", "1391234567x"),
        ("sys_user", "phone", "13800138000\x00hidden"),
        ("sys_user", "status", 2),
        ("sys_user", "status", 0.5),
        ("sys_user", "auth_version", 0),
        ("sys_user", "auth_version", 1.5),
        ("sys_user", "role_id", 5),
        ("sys_user_profile", "level", 100),
        ("sys_user_profile", "gender", 3),
        ("sys_user_profile", "birthday", "2026-02-30"),
        ("sys_user_profile", "birthday", "0000-01-01"),
        ("sys_user_profile", "birthday", "2026-11-27 00:00:00"),
        ("sys_user_profile", "height_cm_x100", 0),
        ("sys_user_profile", "height_cm_x100", 30001),
        ("sys_user_profile", "height_cm_x100", 17500.5),
        ("sys_user_profile", "height_cm_x100", "bad"),
        ("sys_user_profile", "weight_kg_x100", 100000),
        ("sys_user_profile", "create_time", "2026-02-30 08:00:00.000000"),
        ("sys_user_profile", "create_time", "0000-01-01 08:00:00.000000"),
        ("sys_user_profile", "create_time", "2026-11-27 24:00:00.000000"),
        ("sys_user_profile", "create_time", "2026-11-27T08:00:00Z"),
        ("t_store_province", "center_lng_x1e6", 180000001),
        ("t_store_province", "center_lat_x1e6", -90000001),
        ("t_store_province", "center_lng_x1e6", 0.5),
        ("t_store_province", "center_lng_x1e6", None),
        ("t_store", "store_type", 3),
        ("t_store", "is_operating", 2),
        ("t_store", "store_lng_x1e6", -180000001),
        ("t_store", "store_lat_x1e6", None),
        ("t_action", "action_difficulty", 4),
        ("t_action", "applicable_store_type", 4),
        ("t_course", "course_difficulty", 0),
        ("t_course", "duration_minutes", 0),
        ("t_course", "duration_minutes", 10001),
        ("t_course", "duration_minutes", 60.5),
        ("t_course", "max_participants", 0),
        ("t_course", "status", 2),
        ("t_slogan_info", "slogan_content", " "),
        ("t_slogan_info", "slogan_content", "中\x00断"),
        ("t_slogan_info", "status", -1),
    ],
)
def test_raw_sql_rejects_invalid_values(
    connection: Connection, table: str, column: str, value: object
) -> None:
    with pytest.raises(IntegrityError):
        connection.execute(text(f'UPDATE "{table}" SET "{column}" = :value'), {"value": value})


def test_database_enforces_fixed_role_number_and_code(connection: Connection) -> None:
    with pytest.raises(IntegrityError):
        connection.execute(text("UPDATE sys_role SET role_code='USER' WHERE id=1"))
    with pytest.raises(IntegrityError):
        insert_row(connection, "sys_role", id=5, role_code="OTHER", role_name="非法角色")


def test_unique_username_phone_profile_and_permission_pair(connection: Connection) -> None:
    with pytest.raises(IntegrityError):
        insert_row(
            connection,
            "sys_user",
            user_id=3,
            role_id=3,
            username="其他显示名",
            username_key="合成用户1",
            password="合成不可登录占位散列",
        )
    connection.execute(text("UPDATE sys_user SET phone='13900000001' WHERE user_id=1"))
    with pytest.raises(IntegrityError):
        connection.execute(text("UPDATE sys_user SET phone='13900000001' WHERE user_id=2"))
    with pytest.raises(IntegrityError):
        insert_row(connection, "sys_user_profile", profile_id=2, user_id=1)
    with pytest.raises(IntegrityError):
        insert_row(connection, "sys_role_permission", id=2, role_id=3, permission_id=1)
    connection.execute(text("UPDATE sys_user SET phone=NULL"))
    assert (
        connection.exec_driver_sql("SELECT COUNT(*) FROM sys_user WHERE phone IS NULL").scalar_one()
        == 2
    )


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("sys_user_profile", "user_id"),
        ("sys_role_permission", "permission_id"),
        ("t_store", "province_id"),
        ("t_action", "category_id"),
        ("t_course", "category_id"),
    ],
)
def test_raw_sql_rejects_orphan_foreign_keys(
    connection: Connection, table: str, column: str
) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        connection.execute(text(f'UPDATE "{table}" SET "{column}" = 987654'))


@pytest.mark.parametrize(
    "table",
    [
        "sys_role",
        "sys_permission",
        "sys_user",
        "t_store_province",
        "t_action_category",
        "t_course_category",
    ],
)
def test_referenced_rows_cannot_be_deleted(connection: Connection, table: str) -> None:
    before = connection.exec_driver_sql(f'SELECT COUNT(*) FROM "{table}"').scalar_one()
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        connection.exec_driver_sql(f'DELETE FROM "{table}"')
    assert connection.exec_driver_sql(f'SELECT COUNT(*) FROM "{table}"').scalar_one() == before


def test_every_declared_foreign_key_has_real_restrict_action(connection: Connection) -> None:
    inspector = inspect(connection)
    foreign_keys = [
        foreign_key
        for table in inspector.get_table_names()
        for foreign_key in inspector.get_foreign_keys(table)
    ]
    assert len(foreign_keys) >= 20
    assert all(foreign_key["options"].get("ondelete") == "RESTRICT" for foreign_key in foreign_keys)


def test_user_store_keeps_history_and_latest_unbound_marker(connection: Connection) -> None:
    insert_row(connection, "y_user_store", id=1, user_id=1, role_id=3, store_id=1)
    insert_row(connection, "y_user_store", id=2, user_id=1, role_id=3, store_id=1)
    insert_row(connection, "y_user_store", id=3, user_id=1, role_id=3, store_id=None)
    rows = connection.exec_driver_sql(
        "SELECT id, store_id FROM y_user_store WHERE user_id=1 ORDER BY id DESC"
    ).all()
    assert rows == [(3, None), (2, 1), (1, 1)]


def test_unicode_username_display_and_casefold_unique_key(connection: Connection) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        user = User(role_id=3, username="  Straße  ", password="合成不可登录占位散列")
        session.add(user)
        session.flush()
        assert user.username == "Straße"
        assert user.username_key == "strasse"
        session.add(User(role_id=3, username="STRASSE", password="合成不可登录占位散列"))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_exact_scaled_values_and_timezone_round_trip(connection: Connection) -> None:
    local_zone = timezone(timedelta(hours=8))
    local_time = datetime(2026, 11, 27, 8, 30, 15, 123456, tzinfo=local_zone)
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        profile = session.get(UserProfile, 1)
        assert profile is not None
        profile.height_cm = Decimal("175.23")
        profile.weight_kg = Decimal("65.01")
        profile.birthday = date(2000, 2, 29)
        profile.create_time = local_time
        profile.join_time = local_time
        province = session.get(Province, 1)
        store = session.get(Store, 1)
        assert province is not None and store is not None
        province.center_lng = Decimal("121.123456")
        province.center_lat = Decimal("31.654321")
        store.store_lng = Decimal("120.000001")
        store.store_lat = Decimal("30.000001")
        session.flush()
        session.expire_all()
        assert profile.height_cm == Decimal("175.23")
        assert profile.weight_kg == Decimal("65.01")
        assert province.center_lng == Decimal("121.123456")
        assert store.store_lat == Decimal("30.000001")
        assert profile.birthday == date(2000, 2, 29)
        assert profile.create_time == local_time.astimezone(UTC)
        assert profile.create_time.tzinfo is UTC
        assert profile.join_time == local_time
        assert profile.join_time.utcoffset() == timedelta(hours=8)
        assert connection.exec_driver_sql(
            "SELECT height_cm_x100, weight_kg_x100, create_time, join_time "
            "FROM sys_user_profile WHERE profile_id=1"
        ).one() == (17523, 6501, "2026-11-27 00:30:15.123456", "2026-11-27 08:30:15.123456")


@pytest.mark.parametrize(
    "value",
    [
        Decimal("175.231"),
        Decimal("172.50000000000000000000000000000000001"),
        True,
        Decimal("NaN"),
        float("inf"),
    ],
)
def test_scaled_properties_reject_rounding_boolean_and_nonfinite(
    value: Decimal | bool | float,
) -> None:
    profile = UserProfile(user_id=1)
    with pytest.raises(ValueError):
        profile.height_cm = value


def test_scaled_properties_do_not_depend_on_decimal_context_rounding() -> None:
    profile = UserProfile(user_id=1)
    with localcontext() as context:
        context.prec = 2
        profile.height_cm = Decimal("172.50000000000000000000000000000000000")
        assert profile.height_cm_x100 == 17250
        assert profile.height_cm == Decimal("172.50")


def test_last_microsecond_of_day_survives_database_round_trip(connection: Connection) -> None:
    expected = datetime(2026, 11, 27, 23, 59, 59, 999999, tzinfo=UTC)
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        revocation = TokenRevocation(token_hash="b" * 64, expires_at=expected)
        session.add(revocation)
        session.flush()
        session.expire(revocation)
        assert revocation.expires_at == expected
        assert (
            connection.exec_driver_sql(
                "SELECT expires_at FROM sys_token_revocation WHERE token_hash=?", ("b" * 64,)
            ).scalar_one()
            == "2026-11-27 23:59:59.999999"
        )


def test_coordinate_properties_reject_excess_precision() -> None:
    province = Province(province_name="合成省份")
    with pytest.raises(ValueError):
        province.center_lng = Decimal("121.1234567")
    store = Store(store_name="合成门店", store_type=1, province_id=1)
    with pytest.raises(ValueError):
        store.store_lat = True


@pytest.mark.parametrize("column", ["create_time", "join_time", "birthday"])
def test_orm_dates_reject_naive_or_wrong_date_types(connection: Connection, column: str) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        profile = session.get(UserProfile, 1)
        assert profile is not None
        setattr(profile, column, datetime(2026, 11, 27, 8))
        with pytest.raises(StatementError):
            session.flush()
        session.rollback()


def test_business_datetime_does_not_infer_utc_as_shanghai(connection: Connection) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        profile = session.get(UserProfile, 1)
        assert profile is not None
        profile.join_time = datetime(2026, 11, 27, 8, tzinfo=UTC)
        with pytest.raises(StatementError):
            session.flush()
        session.rollback()


def test_updated_at_is_maintained_by_orm_update(connection: Connection) -> None:
    old_time = datetime(2000, 1, 1, tzinfo=UTC)
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        event = ActivityEvent(
            title="合成活动",
            event_date=date(2026, 11, 27),
            location="合成场地",
            status="进行中",
            description="合成内容",
            created_at=old_time,
            updated_at=old_time,
        )
        session.add(event)
        session.flush()
        event.title = "合成活动已更新"
        session.flush()
        session.expire(event)
        assert event.created_at == old_time
        assert event.updated_at > old_time
        assert event.updated_at.tzinfo is UTC


def test_token_revocation_hash_and_expiry_index(connection: Connection) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        expires_at = datetime(2026, 11, 28, tzinfo=UTC)
        session.add(TokenRevocation(token_hash="a" * 64, expires_at=expires_at))
        session.flush()
        session.expire_all()
        assert session.scalar(select(TokenRevocation.expires_at)) == expires_at
    with pytest.raises(IntegrityError):
        insert_row(
            connection,
            "sys_token_revocation",
            token_hash="not-a-sha256",
            expires_at="2026-11-28 00:00:00.000000",
        )


def test_token_revocation_rejects_suffix_after_nul(connection: Connection) -> None:
    with pytest.raises(IntegrityError):
        insert_row(
            connection,
            "sys_token_revocation",
            token_hash="a" * 64 + "\x00hidden",
            expires_at="2026-11-28 00:00:00.000000",
        )


@pytest.fixture
def extended_connection(connection: Connection) -> Connection:
    insert_row(connection, "y_user_action_favorite", favorite_id=1, user_id=1, action_id=1)
    insert_row(connection, "y_user_course_favorite", favorite_id=1, user_id=1, course_id=1)
    for post_id in (1, 2):
        insert_row(
            connection,
            "t_forum_post",
            post_id=post_id,
            user_id=1,
            title=f"合成帖子{post_id}",
            content="合成帖子内容",
        )
    insert_row(
        connection,
        "t_forum_comment",
        comment_id=1,
        post_id=1,
        user_id=1,
        content="合成根评论",
    )
    insert_row(connection, "t_forum_like", like_id=1, post_id=1, user_id=1)
    insert_row(
        connection,
        "t_store_course_schedule",
        schedule_id=1,
        store_id=1,
        course_id=1,
        coach_id=2,
        course_date="2026-11-27",
        start_time="2026-11-27 08:00:00.000000",
        end_time="2026-11-27 09:00:00.000000",
        duration_minutes=60,
        classroom_name="合成教室",
    )
    return connection


@pytest.mark.parametrize(
    ("table", "values"),
    [
        ("y_user_action_favorite", {"favorite_id": 2, "user_id": 1, "action_id": 1}),
        ("y_user_course_favorite", {"favorite_id": 2, "user_id": 1, "course_id": 1}),
        ("t_forum_like", {"like_id": 2, "post_id": 1, "user_id": 1}),
    ],
)
def test_favorite_and_like_pairs_are_unique(
    extended_connection: Connection, table: str, values: dict[str, int]
) -> None:
    with pytest.raises(IntegrityError, match="UNIQUE"):
        insert_row(extended_connection, table, **values)


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("t_forum_post", "like_count", -1),
        ("t_forum_post", "comment_count", -1),
        ("t_forum_post", "like_count", 1.5),
        ("t_forum_post", "status", 2),
        ("t_forum_comment", "status", 2),
        ("t_forum_comment", "content", ""),
        ("t_forum_post", "created_at", "2026-11-27 08:00:00.00000x"),
        ("t_forum_post", "created_at", "2026-11-27 08:00:00.000000+08:00"),
        ("t_store_course_schedule", "course_date", "2026-11-28"),
        ("t_store_course_schedule", "course_date", "2026-02-30"),
        ("t_store_course_schedule", "start_time", "2026-11-27 09:00:00.000000"),
        ("t_store_course_schedule", "start_time", "2026-11-27 08:00:01.000000"),
        ("t_store_course_schedule", "start_time", "2026-11-27 08:00:00.000001"),
        ("t_store_course_schedule", "end_time", "2026-11-27 08:00:00.000000"),
        ("t_store_course_schedule", "end_time", "2026-11-27 09:01:00.000000"),
        ("t_store_course_schedule", "end_time", "2026-11-27 09:00:00.000001"),
        ("t_store_course_schedule", "duration_minutes", 0),
        ("t_store_course_schedule", "duration_minutes", 60.5),
        ("t_store_course_schedule", "status", 2),
    ],
)
def test_community_and_schedule_database_checks(
    extended_connection: Connection, table: str, column: str, value: object
) -> None:
    with pytest.raises(IntegrityError):
        extended_connection.execute(
            text(f'UPDATE "{table}" SET "{column}"=:value'), {"value": value}
        )


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("y_user_action_favorite", "action_id"),
        ("y_user_course_favorite", "course_id"),
        ("t_forum_post", "user_id"),
        ("t_forum_comment", "post_id"),
        ("t_forum_comment", "user_id"),
        ("t_forum_like", "post_id"),
        ("t_store_course_schedule", "store_id"),
        ("t_store_course_schedule", "course_id"),
        ("t_store_course_schedule", "coach_id"),
    ],
)
def test_relation_and_schedule_foreign_keys(
    extended_connection: Connection, table: str, column: str
) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        extended_connection.execute(text(f'UPDATE "{table}" SET "{column}"=987654'))


def test_comments_allow_depth_but_reject_cross_post_and_self_parent(
    extended_connection: Connection,
) -> None:
    for comment_id in range(2, 8):
        insert_row(
            extended_connection,
            "t_forum_comment",
            comment_id=comment_id,
            post_id=1,
            user_id=1,
            parent_id=comment_id - 1,
            content=f"合成深层评论{comment_id}",
        )
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        insert_row(
            extended_connection,
            "t_forum_comment",
            comment_id=8,
            post_id=2,
            user_id=1,
            parent_id=1,
            content="跨帖引用",
        )
    with pytest.raises(IntegrityError):
        insert_row(
            extended_connection,
            "t_forum_comment",
            comment_id=9,
            post_id=1,
            user_id=1,
            parent_id=9,
            content="自身引用",
        )
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        extended_connection.exec_driver_sql("DELETE FROM t_forum_comment WHERE comment_id=1")
    assert (
        extended_connection.exec_driver_sql("SELECT COUNT(*) FROM t_forum_comment").scalar_one()
        == 7
    )


@pytest.mark.parametrize("start_hour", [8, 10, 14, 16, 20])
def test_schedule_accepts_only_documented_start_slots(
    connection: Connection, start_hour: int
) -> None:
    insert_row(
        connection,
        "t_store_course_schedule",
        store_id=1,
        course_id=1,
        coach_id=2,
        course_date="2026-11-27",
        start_time=f"2026-11-27 {start_hour:02}:00:00.000000",
        end_time=f"2026-11-27 {start_hour + 1:02}:00:00.000000",
        duration_minutes=60,
    )


def test_active_schedule_unique_slot_preserves_cancelled_history(
    extended_connection: Connection,
) -> None:
    values: dict[str, object] = {
        "schedule_id": 2,
        "store_id": 1,
        "course_id": 1,
        "course_date": "2026-11-27",
        "start_time": "2026-11-27 08:00:00.000000",
        "end_time": "2026-11-27 09:00:00.000000",
        "duration_minutes": 60,
    }
    with pytest.raises(IntegrityError, match="UNIQUE"):
        insert_row(extended_connection, "t_store_course_schedule", **values)
    values["status"] = 0
    insert_row(extended_connection, "t_store_course_schedule", **values)
    assert (
        extended_connection.exec_driver_sql(
            "SELECT COUNT(*) FROM t_store_course_schedule"
        ).scalar_one()
        == 2
    )


def test_schedule_rejects_duration_when_sqlite_datetime_overflows(connection: Connection) -> None:
    with pytest.raises(IntegrityError):
        insert_row(
            connection,
            "t_store_course_schedule",
            store_id=1,
            course_id=1,
            course_date="9999-12-31",
            start_time="9999-12-31 20:00:00.000000",
            end_time="9999-12-31 21:00:00.000000",
            duration_minutes=10000,
        )


def test_schedule_allows_valid_duration_on_last_supported_date(connection: Connection) -> None:
    insert_row(
        connection,
        "t_store_course_schedule",
        store_id=1,
        course_id=1,
        course_date="9999-12-31",
        start_time="9999-12-31 20:00:00.000000",
        end_time="9999-12-31 21:00:00.000000",
        duration_minutes=60,
    )
    assert (
        connection.exec_driver_sql(
            "SELECT duration_minutes FROM t_store_course_schedule"
        ).scalar_one()
        == 60
    )


@pytest.mark.parametrize(
    ("table", "prefix"),
    [
        ("sys_user", ("role_id", "status", "user_id")),
        ("t_slogan_info", ("status", "slogan_id")),
        ("t_store", ("is_operating", "store_id")),
        ("t_store", ("province_id", "store_type", "store_id")),
        ("t_action", ("category_id", "action_difficulty", "action_id")),
        ("t_action", ("action_difficulty", "action_id")),
        ("t_course", ("status", "category_id", "course_difficulty", "course_id")),
        ("t_course", ("status", "course_id")),
        ("y_user_store", ("user_id", "id")),
        ("y_user_store", ("store_id", "user_id", "id")),
        ("y_user_action_favorite", ("user_id", "created_at", "favorite_id")),
        ("y_user_course_favorite", ("user_id", "created_at", "favorite_id")),
        ("t_forum_post", ("status", "created_at", "post_id")),
        ("t_forum_comment", ("post_id", "status", "created_at", "comment_id")),
        ("t_forum_like", ("post_id", "created_at", "like_id")),
        ("t_store_course_schedule", ("store_id", "course_date", "start_time")),
        ("t_store_course_schedule", ("coach_id", "status", "start_time", "end_time")),
        (
            "t_store_course_schedule",
            ("store_id", "classroom_name", "status", "start_time", "end_time"),
        ),
        ("sys_token_revocation", ("expires_at",)),
    ],
)
def test_required_query_index_prefixes_are_in_real_database(
    connection: Connection, table: str, prefix: tuple[str, ...]
) -> None:
    indexes = inspect(connection).get_indexes(table)
    assert any(tuple(index["column_names"][: len(prefix)]) == prefix for index in indexes)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT store_id FROM y_user_store WHERE user_id=1 ORDER BY id DESC LIMIT 1",
        "SELECT action_id FROM t_action WHERE category_id=1 AND action_difficulty=1 "
        "ORDER BY action_id DESC LIMIT 10",
        "SELECT schedule_id FROM t_store_course_schedule WHERE coach_id=2 AND status=1 "
        "AND start_time < '2026-11-28 00:00:00.000000'",
        "SELECT token_hash FROM sys_token_revocation "
        "WHERE expires_at < '2026-11-28 00:00:00.000000'",
    ],
)
def test_representative_queries_use_index_search(connection: Connection, query: str) -> None:
    plan = connection.exec_driver_sql("EXPLAIN QUERY PLAN " + query).all()
    assert any("SEARCH" in row[3] and "INDEX" in row[3] for row in plan), plan
