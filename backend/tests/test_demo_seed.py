"""正式迁移的临时文件库中验收目录/演示种子及其持久幂等边界。"""

import json
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import bcrypt
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data_setup import SeedError
from app.data_setup import demo as demo_module
from app.data_setup.catalog import init_catalog
from app.data_setup.demo import DEMO_ACCOUNTS, init_demo, validate_password
from app.db.engine import create_sqlite_engine
from app.db.migrations import migrate_database
from app.models import (
    ActionFavorite,
    Base,
    Course,
    CourseFavorite,
    DataBatch,
    ForumComment,
    ForumLike,
    ForumPost,
    Permission,
    Province,
    Role,
    RolePermission,
    Store,
    StoreCourseSchedule,
    User,
    UserStore,
)
from app.models.base import SHANGHAI, utc_now


@pytest.fixture(autouse=True)
def fast_real_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    original = bcrypt.gensalt

    def test_salt(rounds: int = 12, prefix: bytes = b"2b") -> bytes:
        assert rounds == 12
        return original(rounds=4, prefix=prefix)

    # 测试仍执行真实 BCrypt；仅将成本降为4，生产调用必须明确请求12。
    monkeypatch.setattr(bcrypt, "gensalt", test_salt)


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    path = tmp_path / "正式迁移 种子测试" / "joyfit.db"
    migrate_database(path)
    return path


@pytest.fixture
def seed_password() -> str:
    # 每次测试即时合成，不把本地实际密码写入仓库或测试输出。
    class EphemeralPassword(str):
        def __repr__(self) -> str:
            return "'<即时合成口令已隐藏>'"

    return EphemeralPassword(" " + secrets.token_urlsafe(18) + " ")


def database_snapshot(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    with sqlite3.connect(path) as connection:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            table: connection.execute(f'SELECT * FROM "{table}" ORDER BY 1').fetchall()
            for table in tables
        }


def test_catalog_has_exact_four_roles_twenty_four_codes_and_grants(database_path: Path) -> None:
    counts = init_catalog(database_path)
    assert counts == {"roles": 4, "permissions": 24, "role_permissions": 47, "batches": 1}
    expected_codes = {
        "admin:select",
        "manager:select",
        "member:select",
        "profile:all",
        "admin:content:create",
        "admin:content:delete",
        "admin:content:update",
        "admin:users:assign-store",
        "admin:users:create",
        "admin:users:deactivate",
        "admin:users:update",
        "manager:membership:update",
        "manager:schedule:create",
        "manager:schedule:delete",
        "manager:schedule:update",
        "manager:self:update",
        "manager:store:update",
        "member:self:update",
        "profile:comment:create",
        "profile:favorite:write",
        "profile:like:write",
        "profile:post:create",
        "profile:update",
        "profile:upload",
    }
    engine = create_sqlite_engine(database_path)
    try:
        with Session(engine) as session:
            assert session.execute(select(Role.id, Role.role_code).order_by(Role.id)).all() == [
                (1, "ADMIN"),
                (2, "MANAGER"),
                (3, "USER"),
                (4, "COACH"),
            ]
            assert set(session.scalars(select(Permission.permission_code))) == expected_codes
            actual: dict[int, set[str]] = {role_id: set() for role_id in range(1, 5)}
            for role_id, code in session.execute(
                select(RolePermission.role_id, Permission.permission_code).join(
                    Permission, RolePermission.permission_id == Permission.id
                )
            ):
                actual[role_id].add(code)
            assert {key: len(value) for key, value in actual.items()} == {1: 15, 2: 14, 3: 9, 4: 9}
            shared = {
                "profile:all",
                "profile:comment:create",
                "profile:favorite:write",
                "profile:like:write",
                "profile:post:create",
                "profile:update",
                "profile:upload",
            }
            assert actual == {
                1: shared
                | {
                    "admin:select",
                    "admin:content:create",
                    "admin:content:delete",
                    "admin:content:update",
                    "admin:users:assign-store",
                    "admin:users:create",
                    "admin:users:deactivate",
                    "admin:users:update",
                },
                2: shared
                | {
                    "manager:select",
                    "manager:membership:update",
                    "manager:schedule:create",
                    "manager:schedule:delete",
                    "manager:schedule:update",
                    "manager:self:update",
                    "manager:store:update",
                },
                3: shared | {"member:select", "member:self:update"},
                4: shared | {"member:select", "member:self:update"},
            }
            assert "manager:select" not in actual[1]
            assert "admin:select" not in actual[2]
            assert session.scalar(select(func.count()).select_from(User)) == 0
            batch = session.scalar(select(DataBatch))
            assert batch is not None and batch.batch_key == "catalog:v1"
            assert json.loads(batch.manifest_json) == {"version": 1, "counts": counts}
    finally:
        engine.dispose()


def test_demo_has_verifiable_accounts_six_modules_and_consistent_relations(
    database_path: Path, seed_password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden_create_all(*args: object, **kwargs: object) -> None:
        raise AssertionError("种子不得使用create_all")

    monkeypatch.setattr(Base.metadata, "create_all", forbidden_create_all)
    fixed_now = datetime(2026, 11, 27, 16, 30, tzinfo=UTC)
    monkeypatch.setattr(demo_module, "utc_now", lambda: fixed_now)
    counts = init_demo(database_path, seed_password)
    assert counts["users"] == 7 and counts["roles"] == 4 and counts["batches"] == 2
    engine = create_sqlite_engine(database_path)
    try:
        with Session(engine) as session:
            users = list(session.scalars(select(User)))
            assert {user.username for user in users} == {row[0] for row in DEMO_ACCOUNTS}
            assert {user.role_id for user in users} == {1, 2, 3, 4}
            assert len({user.password for user in users}) == 7
            for user in users:
                assert user.status == 1 and user.auth_version == 1
                assert user.username_key == user.username.casefold()
                assert bcrypt.checkpw(seed_password.encode(), user.password.encode())
                assert not bcrypt.checkpw(seed_password.strip().encode(), user.password.encode())
            for table in (
                "t_slogan_info",
                "t_store",
                "t_action",
                "t_course",
                "t_forum_post",
                "t_activity_event",
            ):
                assert (
                    session.scalar(select(func.count()).select_from(Base.metadata.tables[table]))
                    == 2
                )
            assert session.scalar(select(func.count()).select_from(Store)) == 2
            assert session.scalar(select(func.count()).select_from(ActionFavorite)) == 2
            assert session.scalar(select(func.count()).select_from(CourseFavorite)) == 2
            relations = list(session.scalars(select(UserStore)))
            assert len(relations) == 6
            assert all(relation.store_id is not None for relation in relations)
            user_by_id = {user.user_id: user for user in users}
            store_by_user = {relation.user_id: relation.store_id for relation in relations}
            schedules = list(session.scalars(select(StoreCourseSchedule)))
            today = fixed_now.astimezone(SHANGHAI).date()
            assert len(schedules) == 14
            assert {schedule.course_date for schedule in schedules} == {
                today + timedelta(days=offset) for offset in range(1, 8)
            }
            courses = {course.course_id: course for course in session.scalars(select(Course))}
            for schedule in schedules:
                assert schedule.coach_id is not None
                assert user_by_id[schedule.coach_id].role_id == 4
                assert store_by_user[schedule.coach_id] == schedule.store_id
                assert schedule.start_time.hour in {8, 10, 14, 16, 20}
                assert schedule.end_time - schedule.start_time == timedelta(
                    minutes=schedule.duration_minutes
                )
                assert schedule.duration_minutes == courses[schedule.course_id].duration_minutes
            for first in schedules:
                for second in schedules:
                    if first.schedule_id >= second.schedule_id:
                        continue
                    shares_resource = first.coach_id == second.coach_id or (
                        first.store_id == second.store_id
                        and first.classroom_name == second.classroom_name
                    )
                    assert not (
                        shares_resource
                        and first.start_time < second.end_time
                        and second.start_time < first.end_time
                    )
            for post in session.scalars(select(ForumPost)):
                assert post.like_count == session.scalar(
                    select(func.count())
                    .select_from(ForumLike)
                    .where(ForumLike.post_id == post.post_id)
                )
                assert post.comment_count == session.scalar(
                    select(func.count())
                    .select_from(ForumComment)
                    .where(ForumComment.post_id == post.post_id)
                )
            comments = {
                comment.comment_id: comment for comment in session.scalars(select(ForumComment))
            }
            assert any(
                comment.parent_id is not None and comments[comment.parent_id].parent_id is not None
                for comment in comments.values()
            )
            for batch in session.scalars(select(DataBatch)):
                assert seed_password not in batch.manifest_json
                assert "$2" not in batch.manifest_json
                assert set(json.loads(batch.manifest_json)) == {"version", "counts"}
            assert session.connection().exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()


def test_catalog_then_demo_never_restores_revoked_grant(
    database_path: Path, seed_password: str
) -> None:
    init_catalog(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "DELETE FROM sys_role_permission WHERE id = (SELECT MIN(id) FROM sys_role_permission)"
        )
    before = database_snapshot(database_path)
    assert not any(init_catalog(database_path).values())
    assert database_snapshot(database_path) == before
    counts = init_demo(database_path, seed_password)
    assert counts["roles"] == 0 and counts["role_permissions"] == 0
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sys_role_permission").fetchone() == (46,)


def test_demo_rerun_preserves_password_grants_content_and_schedule(
    database_path: Path, seed_password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    init_demo(database_path, seed_password)
    replacement = bcrypt.hashpw(secrets.token_bytes(24), bcrypt.gensalt(rounds=12)).decode()
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE sys_user SET password=? WHERE username_key='joyfit_demo_admin'", (replacement,)
        )
        connection.execute(
            "DELETE FROM sys_role_permission WHERE id=(SELECT MIN(id) FROM sys_role_permission)"
        )
        connection.execute(
            "UPDATE t_course SET course_name='管理员保留的课程修改' "
            "WHERE course_id=(SELECT MIN(course_id) FROM t_course)"
        )
    before = database_snapshot(database_path)

    def forbidden_hash(password: bytes, salt: bytes) -> bytes:
        raise AssertionError("重跑不得生成或重置密码")

    monkeypatch.setattr(bcrypt, "hashpw", forbidden_hash)
    assert not any(init_demo(database_path, secrets.token_urlsafe(18)).values())
    assert not any(init_catalog(database_path).values())
    assert database_snapshot(database_path) == before


@pytest.mark.parametrize("target", ["catalog", "demo"])
def test_unknown_existing_business_data_rejected_without_changes(
    database_path: Path, seed_password: str, target: str
) -> None:
    engine = create_sqlite_engine(database_path)
    try:
        with Session(engine) as session, session.begin():
            session.add(Province(province_name="必须保留的已有省份"))
    finally:
        engine.dispose()
    before = database_snapshot(database_path)
    with pytest.raises(SeedError, match="已有.*业务数据"):
        init_catalog(database_path) if target == "catalog" else init_demo(
            database_path, seed_password
        )
    assert database_snapshot(database_path) == before


@pytest.mark.parametrize("target", ["catalog", "demo"])
def test_import_batch_rejected_even_when_business_tables_are_empty(
    database_path: Path, seed_password: str, target: str
) -> None:
    engine = create_sqlite_engine(database_path)
    try:
        with Session(engine) as session, session.begin():
            session.add(
                DataBatch(
                    kind="legacy-import",
                    batch_key="legacy:fixture",
                    mode="snapshot",
                    source_digest="a" * 64,
                    manifest_json='{"version": 1, "counts": {}}',
                    created_at=utc_now(),
                )
            )
    finally:
        engine.dispose()
    before = database_snapshot(database_path)
    with pytest.raises(SeedError, match="其他数据批次"):
        init_catalog(database_path) if target == "catalog" else init_demo(
            database_path, seed_password
        )
    assert database_snapshot(database_path) == before


def test_demo_failure_rolls_back_catalog_and_all_partial_business_rows(
    database_path: Path, seed_password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = database_snapshot(database_path)

    def interrupted_batch(*args: object, **kwargs: object) -> None:
        raise RuntimeError("合成种子中断")

    monkeypatch.setattr(demo_module, "add_batch", interrupted_batch)
    with pytest.raises(RuntimeError, match="合成种子中断"):
        init_demo(database_path, seed_password)
    assert database_snapshot(database_path) == before


def test_independent_seed_connections_serialize_one_successful_initialization(
    database_path: Path, seed_password: str
) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: init_demo(database_path, seed_password), range(2)))
    assert sorted(result["users"] for result in results) == [0, 7]
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sys_user").fetchone() == (7,)
        assert connection.execute("SELECT COUNT(*) FROM sys_data_batch").fetchone() == (2,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("missing", [True, False])
def test_seed_requires_existing_formally_migrated_database(
    tmp_path: Path, seed_password: str, missing: bool
) -> None:
    path = tmp_path / "unmigrated.db"
    if not missing:
        with sqlite3.connect(path) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
    with pytest.raises(SeedError, match="正式迁移"):
        init_catalog(path)
    with pytest.raises(SeedError, match="正式迁移"):
        init_demo(path, seed_password)
    if missing:
        assert not path.exists()
    else:
        assert database_snapshot(path) == {}


@pytest.mark.parametrize("password", ["123456", "汉" * 24, " " * 6, "x" * 72])
def test_password_contract_accepts_six_characters_and_exact_seventy_two_bytes(
    password: str,
) -> None:
    assert validate_password(password) == password.encode("utf-8")


@pytest.mark.parametrize("password", ["", "12345", "汉" * 25, "x" * 73, "x" * 6 + "\ud800"])
def test_password_contract_rejects_short_overlong_and_invalid_utf8(password: str) -> None:
    with pytest.raises(SeedError):
        validate_password(password)
