"""合成旧数据的严格预检、显式清洗和真实临时 SQLite 隔离导入。"""

import copy
import hashlib
import json
import secrets
import sqlite3
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import bcrypt
import pytest
from sqlalchemy.engine import Connection

from app.data_migration import LEGACY_COLUMNS, SourceBundle, SourceFile, workflow
from app.data_migration.workflow import (
    ImportPlan,
    MigrationError,
    import_database,
    prepare_import,
)
from app.models import Base, DataBatch
from app.models.base import SHANGHAI


class SyntheticHash(str):
    def __repr__(self) -> str:
        return "'<合成格式夹具已隐藏>'"


def legacy_row(table: str, **values: Any) -> dict[str, Any]:
    row: dict[str, Any] = dict.fromkeys(LEGACY_COLUMNS[table])
    row.update(values)
    return row


@pytest.fixture
def legacy_source(tmp_path: Path) -> tuple[SourceBundle, Path]:
    root = tmp_path / "合成旧输入 空格"
    source_file = root / "JoyFit_Sql" / "seed_snapshot.sql"
    source_file.parent.mkdir(parents=True)
    payload = b"-- Synthetic parsed-source fixture; no real personal data.\n"
    source_file.write_bytes(payload)
    tables: dict[str, list[dict[str, Any]]] = {name: [] for name in LEGACY_COLUMNS}
    for key, code in enumerate(("ADMIN", "MANAGER", "USER", "COACH"), 1):
        tables["sys_role"].append(legacy_row("sys_role", id=key, role_code=code, role_name=code))
    permission_codes = ("admin:select", "manager:select", "member:select", "profile:all")
    for key, code in enumerate(permission_codes, 1):
        tables["sys_permission"].append(
            legacy_row("sys_permission", id=key, permission_code=code, permission_name=code)
        )
    grants = ((1, 1), (2, 2), (3, 3), (4, 3), (1, 4), (2, 4), (3, 4), (4, 4))
    for key, (role, permission) in enumerate(grants, 1):
        tables["sys_role_permission"].append(
            legacy_row("sys_role_permission", id=key, role_id=role, permission_id=permission)
        )
    for offset, username in enumerate(
        ("LegacyStraße", "manager-fixture", "user-fixture", "coach-fixture")
    ):
        tables["sys_user"].append(
            legacy_row(
                "sys_user",
                user_id=101 + offset,
                role_id=1 + offset,
                username=username,
                password=SyntheticHash("$2a$04$" + "." * 53),
                phone=int("13" + "0" * 8 + str(offset + 1)),
                status=1,
            )
        )
        tables["sys_user_profile"].append(
            legacy_row(
                "sys_user_profile",
                profile_id=201 + offset,
                user_id=101 + offset,
                level=1,
                gender=0,
                birthday="2000-02-29",
                height_cm=Decimal("175.25"),
                weight_kg=Decimal("65.75"),
                intro='第一行\n第二行，保留空格  "引用"',
                create_time="2026-01-02 00:30:00",
                join_time="2026-01-02 00:30:00",
                expire_date="2027-01-02",
            )
        )
    tables["t_store_province"].append(
        legacy_row(
            "t_store_province",
            province_id=501,
            province_name="合成省份",
            center_lng=Decimal("121.123456"),
            center_lat=Decimal("31.654321"),
        )
    )
    tables["t_store"].append(
        legacy_row(
            "t_store",
            store_id=601,
            store_name="合成门店",
            store_type=1,
            province_id=501,
            province_name="合成省份",
            is_operating=1,
            store_lng=Decimal("121.123456"),
            store_lat=Decimal("31.654321"),
        )
    )
    for key, user_id, role_id in ((1, 102, 2), (2, 103, 3), (3, 104, 4)):
        tables["y_user_store"].append(
            legacy_row(
                "y_user_store",
                id=key,
                user_id=user_id,
                role_id=role_id,
                store_id=601,
                created_at="2026-01-02 00:30:00",
            )
        )
    tables["t_course_category"].append(
        legacy_row("t_course_category", category_id=701, category_name="合成课程分类", status=1)
    )
    tables["t_course"].append(
        legacy_row(
            "t_course",
            course_id=801,
            course_name="合成课程",
            category_id=701,
            course_difficulty=1,
            duration_minutes=60,
            max_participants=20,
            status=1,
        )
    )
    tables["t_action_category"].append(
        legacy_row("t_action_category", category_id=901, category_name="合成动作分类")
    )
    tables["t_action"].append(
        legacy_row(
            "t_action",
            action_id=1001,
            action_name="合成动作",
            category_id=901,
            action_difficulty=1,
            action_steps="第一步\n第二步",
            applicable_store_type=1,
        )
    )
    tables["t_forum_post"].append(
        legacy_row(
            "t_forum_post",
            post_id=1101,
            user_id=103,
            title="合成帖子",
            content="合成正文",
            like_count=1,
            comment_count=2,
            created_at="2026-01-02 00:30:00",
            status=1,
        )
    )
    # 子评论先出现，验证延迟外键仍保留完整父子关系。
    for key, parent in ((1201, 1202), (1202, None)):
        tables["t_forum_comment"].append(
            legacy_row(
                "t_forum_comment",
                comment_id=key,
                post_id=1101,
                user_id=103,
                parent_id=parent,
                content="合成评论",
                created_at="2026-01-02 00:31:00",
                status=1,
            )
        )
    tables["t_forum_like"].append(
        legacy_row(
            "t_forum_like",
            like_id=1301,
            post_id=1101,
            user_id=104,
            created_at="2026-01-02 00:32:00",
        )
    )
    tables["t_store_course_schedule"].append(
        legacy_row(
            "t_store_course_schedule",
            schedule_id=1401,
            store_id=601,
            course_id=801,
            coach_id=104,
            course_date="2026-02-26",
            start_time="2026-02-26 20:00:00",
            classroom_name="合成教室",
            status=1,
            created_at="2026-01-02 00:30:00",
            updated_at="2026-01-02 00:30:00",
        )
    )
    tables["y_user_course_favorite"].append(
        legacy_row(
            "y_user_course_favorite",
            favorite_id=1501,
            user_id=103,
            course_id=801,
            created_at="2026-01-02 00:30:00",
        )
    )
    tables["y_user_action_favorite"].append(
        legacy_row(
            "y_user_action_favorite",
            favorite_id=1601,
            user_id=103,
            action_id=1001,
            created_at="2026-01-02 00:30:00",
        )
    )
    tables["sys_token_revocation"].append(
        legacy_row("sys_token_revocation", token_hash="0" * 64, expires_at="2026-12-31 00:00:00")
    )
    return SourceBundle(
        "snapshot",
        tables,
        (SourceFile("JoyFit_Sql/seed_snapshot.sql", hashlib.sha256(payload).hexdigest()),),
    ), root


def plan_for(source: tuple[SourceBundle, Path], **options: Any) -> ImportPlan:
    bundle, root = source
    return prepare_import(bundle, root, source_timezone="Asia/Shanghai", **options)


def codes(plan: ImportPlan, bucket: str = "errors") -> set[str]:
    return {item["code"] for item in plan.report[bucket]}


def mapping_file(tmp_path: Path, changes: list[dict[str, Any]]) -> Path:
    path = tmp_path / "明确映射.json"
    path.write_text(
        json.dumps({"version": 1, "changes": changes}, ensure_ascii=False), encoding="utf-8"
    )
    return path


def test_preflight_preserves_source_values_and_converts_exact_types(
    legacy_source: tuple[SourceBundle, Path],
) -> None:
    original = copy.deepcopy(legacy_source[0].tables)
    plan = plan_for(legacy_source)
    assert plan.report["valid"], plan.report["errors"]
    assert legacy_source[0].tables == original
    assert plan.report["completeSnapshot"] is True
    assert "old_sessions_excluded" in codes(plan, "warnings")
    user = plan.rows["sys_user"][0]
    assert user["username"] == "LegacyStraße"
    assert user["username_key"] == "legacystrasse"
    assert user["auth_version"] == 1
    assert isinstance(user["phone"], str)
    phone_preserved = user["phone"] == str(original["sys_user"][0]["phone"])
    hash_preserved = user["password"] == original["sys_user"][0]["password"]
    assert phone_preserved is True
    assert hash_preserved is True
    profile = plan.rows["sys_user_profile"][0]
    assert profile["height_cm_x100"] == 17525
    assert profile["weight_kg_x100"] == 6575
    assert profile["create_time"] == datetime(2026, 1, 1, 16, 30, tzinfo=UTC)
    assert profile["join_time"] == datetime(2026, 1, 2, 0, 30, tzinfo=SHANGHAI)
    assert profile["birthday"] == date(2000, 2, 29)
    assert profile["expire_date"] == date(2027, 1, 2)
    assert profile["intro"] == original["sys_user_profile"][0]["intro"]
    assert plan.rows["t_store_province"][0]["center_lng_x1e6"] == 121123456
    schedule = plan.rows["t_store_course_schedule"][0]
    assert schedule["duration_minutes"] == 60
    assert schedule["end_time"] == datetime(2026, 2, 26, 21, tzinfo=SHANGHAI)
    assert "sys_token_revocation" not in plan.rows


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("duplicate-phone", "duplicate_key"),
        ("unicode-casefold", "duplicate_key"),
        ("orphan", "orphan_reference"),
        ("invalid-date", "invalid_value"),
        ("missing-column", "missing_source_column"),
        ("null-audit", "schema_constraint"),
        ("cycle", "comment_cycle"),
        ("counter", "forum_counter_mismatch"),
        ("hash-format", "bcrypt_hash_invalid"),
        ("username-whitespace", "username_not_trimmed"),
        ("overprecision", "invalid_value"),
    ],
)
def test_strict_preflight_reports_conflicts_without_silent_repair(
    legacy_source: tuple[SourceBundle, Path], case: str, expected: str
) -> None:
    rows = legacy_source[0].tables
    if case == "duplicate-phone":
        rows["sys_user"][1]["phone"] = rows["sys_user"][0]["phone"]
    elif case == "unicode-casefold":
        rows["sys_user"][1]["username"] = "LEGACYSTRASSE"
    elif case == "orphan":
        rows["t_forum_post"][0]["user_id"] = 9999
    elif case == "invalid-date":
        rows["sys_user_profile"][0]["birthday"] = "2026-02-30"
    elif case == "missing-column":
        del rows["sys_user"][0]["real_name"]
    elif case == "null-audit":
        rows["t_forum_like"][0]["created_at"] = None
    elif case == "cycle":
        rows["t_forum_comment"][1]["parent_id"] = 1201
    elif case == "counter":
        rows["t_forum_post"][0]["comment_count"] = 88
    elif case == "hash-format":
        rows["sys_user"][0]["password"] = SyntheticHash("not-a-bcrypt-hash")
    elif case == "username-whitespace":
        rows["sys_user"][0]["username"] = " padded-fixture "
    elif case == "overprecision":
        rows["sys_user_profile"][0]["height_cm"] = Decimal("175.251")
    original = copy.deepcopy(rows)
    plan = plan_for(legacy_source)
    assert plan.report["valid"] is False
    assert expected in codes(plan)
    assert rows == original
    assert not any(
        item["code"] == "duplicate_phone_group_to_null" for item in plan.report["changes"]
    )


def test_explicit_mapping_resolves_each_conflict_and_records_digest(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    rows = legacy_source[0].tables
    rows["sys_user"][1]["phone"] = rows["sys_user"][0]["phone"]
    rows["t_forum_post"][0]["user_id"] = 9999
    rows["t_forum_post"][0]["like_count"] = 9
    changes = [
        {"table": "sys_user", "pk": 102, "field": "phone", "value": None},
        {"table": "t_forum_post", "pk": 1101, "field": "user_id", "value": 103},
        {"table": "t_forum_post", "pk": 1101, "field": "like_count", "value": 1},
    ]
    path = mapping_file(tmp_path, changes)
    plan = plan_for(legacy_source, mapping_path=path)
    assert plan.report["valid"], plan.report["errors"]
    explicit = [item for item in plan.report["changes"] if item["code"] == "explicit_mapping"]
    assert len(explicit) == len(changes)
    assert plan.report["mappingDigest"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert plan.rows["sys_user"][1]["phone"] is None
    assert len(plan.rows["sys_user"]) == 4
    assert rows["t_forum_post"][0]["user_id"] == 9999
    serialized = json.dumps(plan.report, ensure_ascii=False)
    report_is_redacted = all(
        str(row["password"]) not in serialized
        and str(row["phone"]) not in serialized
        and str(row["username"]) not in serialized
        for row in rows["sys_user"]
    )
    assert report_is_redacted is True


@pytest.mark.parametrize("field", ["password", "user_id", "unknown_column"])
def test_mapping_rejects_credentials_primary_keys_and_unknown_fields(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path, field: str
) -> None:
    path = mapping_file(tmp_path, [{"table": "sys_user", "pk": 101, "field": field, "value": None}])
    with pytest.raises(MigrationError, match="^mapping_invalid$"):
        plan_for(legacy_source, mapping_path=path)


def test_demo_sanitization_nulls_the_entire_conflicting_phone_group(
    legacy_source: tuple[SourceBundle, Path],
) -> None:
    users = legacy_source[0].tables["sys_user"]
    for user in users[1:3]:
        user["phone"] = users[0]["phone"]
    plan = plan_for(legacy_source, policy="sanitize-demo", source_kind="demo")
    assert plan.report["valid"], plan.report["errors"]
    assert all(row["phone"] is None for row in plan.rows["sys_user"][:3])
    assert plan.rows["sys_user"][3]["phone"] is not None
    affected = {
        item["id"]
        for item in plan.report["changes"]
        if item["code"] == "duplicate_phone_group_to_null"
    }
    assert affected == {101, 102, 103}
    assert users[0]["phone"] is not None


def test_demo_sanitization_is_refused_for_real_sources(
    legacy_source: tuple[SourceBundle, Path],
) -> None:
    with pytest.raises(MigrationError, match="^sanitize_requires_demo_source$"):
        plan_for(legacy_source, policy="sanitize-demo", source_kind="real")


def test_source_timezone_is_explicit_and_allowlisted(
    legacy_source: tuple[SourceBundle, Path],
) -> None:
    bundle, root = legacy_source
    with pytest.raises(MigrationError, match="^source_timezone_required$"):
        prepare_import(bundle, root, source_timezone="Europe/Berlin")


def test_isolated_import_preserves_keys_hashes_and_excludes_old_sessions(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    plan = plan_for(legacy_source)
    runtime = tmp_path / "runtime-existing.db"
    runtime.write_bytes(b"Existing runtime must never be selected or replaced.")
    previous = runtime.read_bytes()
    target = tmp_path / "隔离验收 空格" / "imported.db"
    result = import_database(plan, target)
    assert result["operation"] == "imported-isolated"
    assert result["selectedForRuntime"] is False
    assert runtime.read_bytes() == previous
    with sqlite3.connect(target) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT user_id FROM sys_user ORDER BY user_id").fetchall() == [
            (101,),
            (102,),
            (103,),
            (104,),
        ]
        saved = connection.execute("SELECT password FROM sys_user WHERE user_id=101").fetchone()
        hash_preserved = (
            saved is not None and saved[0] == legacy_source[0].tables["sys_user"][0]["password"]
        )
        assert hash_preserved is True
        assert connection.execute("SELECT count(*) FROM sys_token_revocation").fetchone() == (0,)
        assert connection.execute(
            "SELECT parent_id FROM t_forum_comment WHERE comment_id=1201"
        ).fetchone() == (1202,)
        for table, expected in result["importCounts"].items():
            assert connection.execute(f'SELECT count(*) FROM "{table}"').fetchone() == (expected,)
        batch = connection.execute(
            f'SELECT kind, manifest_json FROM "{DataBatch.__tablename__}"'
        ).fetchone()
        assert batch is not None and batch[0] == "legacy-import"
        manifest = json.loads(batch[1])
        assert manifest["sourceDigest"] == plan.report["sourceDigest"]
        assert manifest["importCounts"] == result["importCounts"]


def test_existing_target_is_refused_without_touching_its_bytes(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    plan = plan_for(legacy_source)
    target = tmp_path / "must-preserve.db"
    target.write_bytes(b"unrelated existing database")
    before = target.read_bytes()
    with pytest.raises(MigrationError, match="^target_exists$"):
        import_database(plan, target)
    assert target.read_bytes() == before


def test_partial_csv_requires_acknowledgement_even_when_references_are_complete(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    bundle, root = legacy_source
    partial = SourceBundle("csv", bundle.tables, bundle.files)
    plan = prepare_import(partial, root, source_timezone="Asia/Shanghai")
    assert plan.report["valid"], plan.report["errors"]
    assert plan.report["completeSnapshot"] is False
    target = tmp_path / "partial.db"
    with pytest.raises(MigrationError, match="^partial_source_requires_acknowledgement$"):
        import_database(plan, target)
    assert not target.exists()
    assert import_database(plan, target, allow_partial=True)["completeSnapshot"] is False


@pytest.mark.parametrize("part", ["rows", "completeSnapshot", "importCounts"])
def test_import_rejects_post_validation_plan_changes(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path, part: str
) -> None:
    plan = plan_for(legacy_source)
    if part == "rows":
        plan.rows["sys_user"][0]["username"] = "changed-after-preflight"
    elif part == "completeSnapshot":
        plan.report["completeSnapshot"] = False
    else:
        plan.report["importCounts"]["sys_user"] = 99
    target = tmp_path / "tampered.db"
    with pytest.raises(MigrationError, match="^plan_changed_after_validation$"):
        import_database(plan, target)
    assert not target.exists()


def test_missing_external_and_existing_images_have_explicit_separate_outcomes(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    image_root = tmp_path / "历史图片"
    image_root.mkdir()
    image_bytes = (
        bytes.fromhex("89504e470d0a1a0a") + b"Synthetic asset bytes; not an upload decoder test."
    )
    (image_root / "present.png").write_bytes(image_bytes)
    profiles = legacy_source[0].tables["sys_user_profile"]
    profiles[0]["avatar_url"] = "http://localhost:8080/avatar/present.png"
    profiles[1]["avatar_url"] = "/uploads/avatar/missing.png"
    profiles[2]["avatar_url"] = "https://example.invalid/avatar/external.png"
    plan = plan_for(legacy_source, image_root=image_root)
    assert plan.report["valid"], plan.report["errors"]
    assert plan.rows["sys_user_profile"][0]["avatar_url"] == "/uploads/avatar/present.png"
    assert set(plan.assets) == {"present.png"}
    assert {"image_missing", "external_image_not_downloaded"} <= codes(plan, "warnings")
    target = tmp_path / "assets.db"
    import_database(plan, target)
    copied = target.with_name(target.name + ".assets") / "uploads" / "avatar" / "present.png"
    assert copied.read_bytes() == image_bytes
    assert not copied.with_name("missing.png").exists()
    assert not copied.with_name("external.png").exists()


@pytest.mark.parametrize(
    "url",
    [
        "/avatar/../outside.png",
        "/avatar/%2e%2e/outside.png",
        "/avatar/%5coutside.png",
        "/avatar/drive:outside.png",
        "/avatar/%00outside.png",
        "javascript:alert(1)",
    ],
)
def test_image_paths_cannot_escape_the_explicit_root(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path, url: str
) -> None:
    root = tmp_path / "images"
    root.mkdir()
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"Must not be read or copied from outside the image root.")
    legacy_source[0].tables["sys_user_profile"][0]["avatar_url"] = url
    plan = plan_for(legacy_source, image_root=root)
    assert plan.report["valid"] is False
    assert "image_path_invalid" in codes(plan)
    assert not plan.assets


def test_changed_asset_is_refused_and_business_transaction_does_not_start(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    image = image_root / "changing.png"
    image.write_bytes(b"Synthetic original asset")
    legacy_source[0].tables["sys_user_profile"][0]["avatar_url"] = "/avatar/changing.png"
    plan = plan_for(legacy_source, image_root=image_root)
    assert plan.report["valid"], plan.report["errors"]
    image.write_bytes(b"Synthetic changed asset")
    target = tmp_path / "changed-asset.db"
    with pytest.raises(MigrationError, match="^isolated_import_failed_target_preserved$"):
        import_database(plan, target)
    assert target.exists()
    with sqlite3.connect(target) as connection:
        assert connection.execute("SELECT count(*) FROM sys_user").fetchone() == (0,)


def test_failed_business_import_rolls_back_every_table_and_batch(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = plan_for(legacy_source)
    original = workflow._insert_rows

    def fail_after_rows(
        connection: Connection, rows: workflow.Rows, report: dict[str, Any] | None
    ) -> None:
        original(connection, rows, report)
        raise MigrationError("synthetic_post_insert_failure")

    monkeypatch.setattr(workflow, "_insert_rows", fail_after_rows)
    target = tmp_path / "rolled-back.db"
    with pytest.raises(MigrationError, match="^isolated_import_failed_target_preserved$"):
        import_database(plan, target)
    assert target.exists()
    with sqlite3.connect(target) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        for table in workflow.IMPORT_ORDER:
            assert connection.execute(f'SELECT count(*) FROM "{table}"').fetchone() == (0,)
        assert connection.execute(
            f'SELECT count(*) FROM "{DataBatch.__tablename__}"'
        ).fetchone() == (0,)


def test_known_legacy_difficulty_four_is_attributed_to_its_real_constraint(
    legacy_source: tuple[SourceBundle, Path],
) -> None:
    legacy_source[0].tables["t_course"][0]["course_difficulty"] = 4
    plan = plan_for(legacy_source)
    issues = [
        item
        for item in plan.report["errors"]
        if item["code"] == "schema_constraint" and item["table"] == "t_course"
    ]
    assert plan.report["valid"] is False
    assert issues
    known = {constraint.name for constraint in Base.metadata.tables["t_course"].constraints}
    assert any(
        item.get("field") == "course_difficulty" and item.get("constraint") in known
        for item in issues
    )


def test_invalid_preflight_never_reserves_an_import_target(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    legacy_source[0].tables["t_forum_post"][0]["user_id"] = 9999
    plan = plan_for(legacy_source)
    target = tmp_path / "must-not-be-created.db"
    with pytest.raises(MigrationError, match="^preflight_failed$"):
        import_database(plan, target)
    assert not target.exists()


def test_asset_link_retargeted_after_preflight_cannot_read_outside_its_root(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    image = image_root / "drift.png"
    image_bytes = b"Same synthetic bytes make digest comparison alone insufficient."
    image.write_bytes(image_bytes)
    outside = tmp_path / "outside.png"
    outside.write_bytes(image_bytes)
    legacy_source[0].tables["sys_user_profile"][0]["avatar_url"] = "/avatar/drift.png"
    plan = plan_for(legacy_source, image_root=image_root)
    assert plan.report["valid"], plan.report["errors"]
    image.unlink()
    try:
        image.symlink_to(outside)
    except OSError:
        pytest.skip("Windows 当前账户不允许创建符号链接；其余路径边界测试仍须通过。")
    target = tmp_path / "link-drift.db"
    with pytest.raises(MigrationError, match="^isolated_import_failed_target_preserved$"):
        import_database(plan, target)
    assert target.exists()
    assert not (target.with_name(target.name + ".assets") / "uploads/avatar/drift.png").exists()
    with sqlite3.connect(target) as connection:
        assert connection.execute("SELECT count(*) FROM sys_user").fetchone() == (0,)


def test_real_bcrypt_2a_hash_survives_import_and_still_verifies(
    legacy_source: tuple[SourceBundle, Path], tmp_path: Path
) -> None:
    # 即时合成、不输出口令；覆盖旧 Java BCrypt 使用的 $2a$ 格式兼容入口。
    secret_bytes = (" " + secrets.token_urlsafe(24) + " ").encode("utf-8")
    legacy_hash = SyntheticHash(
        bcrypt.hashpw(secret_bytes, bcrypt.gensalt(rounds=4, prefix=b"2a")).decode("ascii")
    )
    legacy_source[0].tables["sys_user"][0]["password"] = legacy_hash
    plan = plan_for(legacy_source)
    assert plan.report["valid"], plan.report["errors"]
    target = tmp_path / "real-2a.db"
    import_database(plan, target)
    with sqlite3.connect(target) as connection:
        saved = connection.execute("SELECT password FROM sys_user WHERE user_id=101").fetchone()
    assert saved is not None
    unchanged = saved[0] == legacy_hash
    verified = bcrypt.checkpw(secret_bytes, saved[0].encode("ascii"))
    assert unchanged is True
    assert verified is True
