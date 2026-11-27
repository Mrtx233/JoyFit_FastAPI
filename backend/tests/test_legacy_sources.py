"""脱敏合成夹具验证严格输入选择、SQL词法边界及无表头CSV。"""

import csv
import hashlib
from decimal import Decimal
from pathlib import Path

import pytest

from app.data_migration import LEGACY_COLUMNS, LegacySourceError, load_legacy_source
from app.data_migration.sources import CSV_FILES, SQL_FILES
from app.data_migration.sql_parser import parse_sql_inserts

SAMPLE_COLUMNS = {"sample": ("id", "text", "number", "optional")}


def write_source(root: Path, relative_path: str, content: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def make_csv_source(root: Path) -> None:
    for relative_path in CSV_FILES:
        write_source(root, relative_path, "")


def test_sql_extracts_exact_literals_multiline_and_comments() -> None:
    sql = r"""
-- 外部 INSERT INTO sample VALUES (999, '不应读取', 0, NULL);
SET NAMES utf8mb4;
/* 注释里的 ; VALUES (1,2) INSERT 不生效 */
INSERT /* 列前注释 */ INTO `sample` (`id`, `text`, `number`, `optional`) VALUES
(1, '中文,分号;括号()--#/*值*/\n下一行', 175.2300, NULL),
(+2, '单引号''及\'、双引号\"、反斜杠\\', -0.0025, 'NULL');
# 另一种旧MySQL注释
INSERT INTO sample VALUES (3, "双引号字符串", 1.250e2, '');
COMMIT;
"""
    rows = parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"]
    assert rows == [
        {
            "id": 1,
            "text": "中文,分号;括号()--#/*值*/\n下一行",
            "number": Decimal("175.2300"),
            "optional": None,
        },
        {
            "id": 2,
            "text": "单引号'及'、双引号\"、反斜杠\\",
            "number": Decimal("-0.0025"),
            "optional": "NULL",
        },
        {"id": 3, "text": "双引号字符串", "number": Decimal("1.250e2"), "optional": ""},
    ]
    assert isinstance(rows[0]["number"], Decimal)


def test_sql_supports_quoted_newline_and_comment_between_literals() -> None:
    sql = "INSERT INTO sample VALUES (1, '第一行\n第二行,含逗号', /*安全注释*/ .125, null)"
    assert parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"][0] == {
        "id": 1,
        "text": "第一行\n第二行,含逗号",
        "number": Decimal(".125"),
        "optional": None,
    }


@pytest.mark.parametrize("delimiter", ["$$", "//"])
def test_stored_procedure_is_ignored_as_one_delimited_statement(delimiter: str) -> None:
    sql = f"""
DELIMITER {delimiter}
CREATE PROCEDURE ignored_seed()
BEGIN
    INSERT INTO sample VALUES (999, '过程内不能导入; VALUES', 0, NULL);
    IF 1 THEN
        INSERT INTO unknown_private_table VALUES ('不执行');
    END IF;
END{delimiter}
DELIMITER ;
INSERT INTO sample VALUES (1, '顶层', 1, NULL);
"""
    rows = parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"]
    assert len(rows) == 1 and rows[0]["id"] == 1


def test_ddl_set_transactions_and_executable_comments_are_not_data() -> None:
    sql = """
CREATE TABLE ignored (id INT, note VARCHAR(200) DEFAULT 'INSERT INTO sample;');
SET @ignore = 'INSERT INTO sample VALUES (9,9,9,9)';
START TRANSACTION;
/*!80000 INSERT INTO sample VALUES (8,'不执行',0,NULL) */;
ALTER TABLE sample ADD COLUMN ignored INT;
DROP TABLE ignored;
COMMIT;
"""
    assert parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS) == {}


@pytest.mark.parametrize(
    "control",
    [
        "USE `legacy_database`",
        "SET NAMES utf8mb4",
        "SET @previous = @@SESSION.FOREIGN_KEY_CHECKS",
        "SET SESSION FOREIGN_KEY_CHECKS = 0",
        "SET FOREIGN_KEY_CHECKS = 1",
        "SET SESSION FOREIGN_KEY_CHECKS = @previous",
        "SET @literal = 'ignored; INSERT INTO sample'",
        "SET @literal = 1",
        "SET @literal = NULL",
        "START TRANSACTION",
        "BEGIN",
        "BEGIN WORK",
        "COMMIT",
        "COMMIT WORK",
        "ROLLBACK",
        "ROLLBACK WORK",
        "CREATE DATABASE IF NOT EXISTS legacy_database",
        "CREATE TABLE ignored (id INT)",
        "CREATE VIEW ignored AS SELECT 1",
        "CREATE INDEX ignored ON sample (id)",
        "ALTER TABLE sample ADD COLUMN ignored INT",
        "DROP TABLE ignored",
        "DROP PROCEDURE IF EXISTS ignored",
    ],
)
def test_only_explicit_control_forms_are_inert(control: str) -> None:
    sql = f"{control}; INSERT INTO sample VALUES (1,'顶层数据',1,NULL);"
    assert parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"] == [
        {"id": 1, "text": "顶层数据", "number": 1, "optional": None}
    ]


@pytest.mark.parametrize(
    "control",
    [
        "UPDATE sample SET text='PRIVATE-SYNTHETIC'",
        "DELETE FROM sample WHERE id=1",
        "TRUNCATE TABLE sample",
        "REPLACE INTO sample VALUES (1,'x',1,NULL)",
        "WITH x AS (SELECT 1) DELETE FROM sample",
        "CALL ignored_seed()",
        "LOAD DATA INFILE 'PRIVATE-SYNTHETIC' INTO TABLE sample",
        "SELECT 1 INTO OUTFILE 'PRIVATE-SYNTHETIC'",
        "GRANT ALL ON sample TO ignored",
        "CREATE USER ignored",
        "CREATE UNKNOWN ignored",
        "ALTER USER ignored",
        "DROP USER ignored",
        "START UNKNOWN",
        "ROLLBACK TO SAVEPOINT ignored",
        "SAVEPOINT ignored",
        "BEGIN INSERT INTO sample VALUES (9,'nested',1,NULL)",
        "SET sql_mode='NO_BACKSLASH_ESCAPES'",
        "SET SESSION sql_mode='ANSI_QUOTES'",
        "SET @literal=1, sql_mode='ANSI_QUOTES'",
        "SET NAMES latin1",
        "SET SESSION FOREIGN_KEY_CHECKS = 2",
        "USE first_database SECOND_COMMAND",
        "UNKNOWN PRIVATE-SYNTHETIC",
        "`UPDATE` sample",
        "'UPDATE sample'",
        "12345",
        "?",
    ],
)
def test_unknown_non_insert_cannot_silently_discard_semantics(control: str) -> None:
    sql = f"INSERT INTO sample VALUES (1,'合法数据',1,NULL);\n{control};"
    with pytest.raises(LegacySourceError, match="unsupported_statement") as caught:
        parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS, source_name="seed_snapshot.sql")
    assert caught.value.line == 2
    assert "PRIVATE-SYNTHETIC" not in str(caught.value)


@pytest.mark.parametrize("command", ["CALL ignored_seed()", "UPDATE sample SET id=2"])
def test_custom_delimiter_does_not_allow_unknown_top_level_commands(command: str) -> None:
    sql = f"DELIMITER $$\n{command}$$\nDELIMITER ;\n"
    with pytest.raises(LegacySourceError, match="unsupported_statement"):
        parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)


def test_ignored_ddl_does_not_decode_its_non_data_string_escapes() -> None:
    sql = r"""
CREATE TABLE ignored (note VARCHAR(100) DEFAULT 'ignored\q');
DELIMITER $$
CREATE PROCEDURE p() BEGIN SELECT 'ignored\q'; END$$
DELIMITER ;
INSERT INTO sample VALUES (1,'实际数据',1,NULL);
"""
    assert len(parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"]) == 1


def test_decimal_literals_keep_precision_without_float_conversion() -> None:
    value = "123456789.123456789012345678900"
    sql = f"INSERT INTO sample VALUES (1,'精确数字',{value},NULL);"
    result = parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)["sample"][0]["number"]
    assert isinstance(result, Decimal)
    assert result.as_tuple() == Decimal(value).as_tuple()


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT IGNORE INTO sample VALUES (1,'x',1,NULL)",
        "INSERT OR REPLACE INTO sample VALUES (1,'x',1,NULL)",
        "REPLACE INTO sample VALUES (1,'x',1,NULL)",
        "WITH x AS (SELECT 1) INSERT INTO sample VALUES (1,'x',1,NULL)",
        "INSERT INTO sample SELECT 1,'x',1,NULL",
        "INSERT INTO sample SET id=1",
        "INSERT INTO sample VALUES (1,'x',1,NULL) ON DUPLICATE KEY UPDATE id=1",
        "INSERT INTO sample VALUES (1,'x',1,NULL) ON CONFLICT DO NOTHING",
        "INSERT INTO sample VALUES (1,'x',NOW(),NULL)",
        "INSERT INTO sample VALUES (1,'x',CURRENT_TIMESTAMP,NULL)",
        "INSERT INTO sample VALUES (1,'x',DEFAULT,NULL)",
        "INSERT INTO sample VALUES (1,'x',0x01,NULL)",
        "INSERT INTO sample VALUES (1,'x',1+1,NULL)",
        "INSERT INTO sample VALUES (1,'x',1--2,NULL)",
        "INSERT INTO sample VALUES (1,'x',:number,NULL)",
        "INSERT INTO sample VALUES (1,'x',1e,NULL)",
        "INSERT INTO sample VALUES (1,'x',NaN,NULL)",
        "INSERT INTO sample VALUES (1,'x',1,NULL),",
        "INSERT INTO sample VALUES (1,'x',1)",
        "INSERT INTO sample VALUES (1,'x',1,NULL,5)",
        "INSERT INTO sample VALUES (1,'x' 'y',1,NULL)",
        "INSERT INTO sample (id,id) VALUES (1,1)",
        "INSERT INTO sample (id,unknown) VALUES (1,1)",
        "INSERT INTO unknown_table VALUES (1,'x',1,NULL)",
        "INSERT INTO legacy.sample VALUES (1,'x',1,NULL)",
        "INSERT INTO sample VALUES (1, _utf8mb4'x',1,NULL)",
        r"INSERT INTO sample VALUES (1,'unsupported\q',1,NULL)",
        "INSERT INTO sample VALUES (1,'unclosed,1,NULL)",
        "/* unclosed",
        "DELIMITER unsupported\nINSERT INTO sample VALUES (1,'x',1,NULL)",
        "DELIMITER $$\nCREATE PROCEDURE p() BEGIN SELECT 1;",
        "CREATE PROCEDURE p() BEGIN INSERT INTO sample VALUES (1,'x',1,NULL); END;",
    ],
)
def test_unsupported_sql_is_rejected_explicitly(sql: str) -> None:
    with pytest.raises(LegacySourceError):
        parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS)


def test_error_has_safe_location_without_original_values_or_absolute_path() -> None:
    secret = "合成敏感值不得出现在错误"
    sql = f"-- 第一行\nINSERT INTO sample VALUES\n(1,'{secret}',NOW(),NULL);"
    with pytest.raises(LegacySourceError) as caught:
        parse_sql_inserts(sql, table_columns=SAMPLE_COLUMNS, source_name="JoyFit_Sql/seed_base.sql")
    assert caught.value.line == 3
    assert caught.value.column > 1
    assert secret not in str(caught.value) + repr(caught.value)
    assert "NOW" not in str(caught.value)
    assert caught.value.source_name == "JoyFit_Sql/seed_base.sql"


def test_base_full_loads_exactly_three_files_and_never_snapshot_or_glob(tmp_path: Path) -> None:
    for identifier, relative_path in enumerate(SQL_FILES["base-full"], 1):
        write_source(
            tmp_path,
            relative_path,
            f"INSERT INTO sys_permission VALUES ({identifier},'synthetic:{identifier}',"
            "'合成权限',NULL);",
        )
    write_source(tmp_path, SQL_FILES["snapshot"][0], "INSERT IGNORE INTO unknown VALUES (999);")
    write_source(
        tmp_path, "JoyFit_Sql/seed_unexpected.sql", "INSERT IGNORE INTO unknown VALUES (888);"
    )
    bundle = load_legacy_source(tmp_path, "base-full")
    assert bundle.mode == "base-full"
    assert len(bundle.tables) == 21
    assert [row["id"] for row in bundle.tables["sys_permission"]] == [1, 2, 3]
    assert tuple(file.relative_path for file in bundle.files) == SQL_FILES["base-full"]
    for file in bundle.files:
        assert (
            file.sha256 == hashlib.sha256((tmp_path / file.relative_path).read_bytes()).hexdigest()
        )
        assert not Path(file.relative_path).is_absolute()


def test_snapshot_is_independent_and_utf8_bom_is_supported(tmp_path: Path) -> None:
    relative_path = SQL_FILES["snapshot"][0]
    write_source(
        tmp_path, relative_path, "\ufeffINSERT INTO sys_role VALUES (3,'USER','合成会员');"
    )
    bundle = load_legacy_source(tmp_path, "snapshot")
    assert len(bundle.files) == 1
    assert bundle.tables["sys_role"] == [{"id": 3, "role_code": "USER", "role_name": "合成会员"}]
    assert bundle.tables["sys_token_revocation"] == []
    assert "合成会员" not in repr(bundle)


@pytest.mark.parametrize(
    "content", ["", "-- 只有注释", "SET NAMES utf8mb4; CREATE TABLE ignored(id INT);"]
)
def test_empty_sql_seed_cannot_masquerade_as_complete_source(tmp_path: Path, content: str) -> None:
    write_source(tmp_path, SQL_FILES["snapshot"][0], content)
    with pytest.raises(LegacySourceError, match="sql_without_insert_data"):
        load_legacy_source(tmp_path, "snapshot")


@pytest.mark.parametrize("mode", ["", "auto", "base-full,snapshot", "snapshot+csv", "CSV"])
def test_source_modes_are_explicit_and_mutually_exclusive(tmp_path: Path, mode: str) -> None:
    with pytest.raises(LegacySourceError, match="invalid_source_mode"):
        load_legacy_source(tmp_path, mode)


def test_missing_required_source_does_not_fall_back_or_leak_root(tmp_path: Path) -> None:
    write_source(
        tmp_path, SQL_FILES["base-full"][0], "INSERT INTO sys_role VALUES (3,'USER','合成会员');"
    )
    with pytest.raises(LegacySourceError) as caught:
        load_legacy_source(tmp_path, "base-full")
    assert caught.value.code == "source_file_unavailable"
    assert str(tmp_path) not in str(caught.value)
    assert caught.value.source_name == SQL_FILES["base-full"][1]


def test_csv_fixed_ddl_order_empty_files_empty_values_and_quoted_multiline(tmp_path: Path) -> None:
    make_csv_source(tmp_path)
    text = '第一行,有逗号\r\n第二行有"引号"\n第三行'
    action = ["1", "合成动作", "1", "", "", text, "NULL", "", ""]
    path = tmp_path / "JoyFit_Sql_Csv/t_action.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        csv.writer(target).writerow(action)
    bundle = load_legacy_source(tmp_path, "csv")
    assert len(bundle.files) == 20
    assert len(bundle.tables["t_action"]) == 1
    row = bundle.tables["t_action"][0]
    assert tuple(row) == LEGACY_COLUMNS["t_action"]
    assert row["action_id"] == "1"
    assert row["action_steps"] == text
    assert row["action_difficulty"] == ""
    assert row["attention_points"] == "NULL"
    assert bundle.tables["t_forum_like"] == []
    assert bundle.tables["t_store_course_schedule"] == []
    assert bundle.tables["sys_token_revocation"] == []


@pytest.mark.parametrize(
    "content", ["1,2\n", "1,2,3,4,5\n", '"unclosed\n', '"closed"x,2,3,4\n', "\n"]
)
def test_invalid_csv_never_returns_partial_bundle(tmp_path: Path, content: str) -> None:
    make_csv_source(tmp_path)
    write_source(tmp_path, "JoyFit_Sql_Csv/sys_permission.csv", content)
    with pytest.raises(LegacySourceError):
        load_legacy_source(tmp_path, "csv")


def test_csv_missing_file_is_not_treated_as_empty_table(tmp_path: Path) -> None:
    make_csv_source(tmp_path)
    (tmp_path / CSV_FILES[-1]).unlink()
    with pytest.raises(LegacySourceError, match="source_file_unavailable"):
        load_legacy_source(tmp_path, "csv")


def test_csv_column_error_reports_logical_reader_line_without_values(tmp_path: Path) -> None:
    make_csv_source(tmp_path)
    write_source(
        tmp_path,
        "JoyFit_Sql_Csv/sys_permission.csv",
        "1,synthetic:read,合成权限,\n2,PRIVATE-SYNTHETIC\n",
    )
    with pytest.raises(LegacySourceError) as caught:
        load_legacy_source(tmp_path, "csv")
    assert caught.value.line == 2
    assert "PRIVATE-SYNTHETIC" not in str(caught.value)


def test_invalid_encoding_has_no_original_content_in_error(tmp_path: Path) -> None:
    relative_path = SQL_FILES["snapshot"][0]
    path = tmp_path / relative_path
    path.parent.mkdir(parents=True)
    path.write_bytes(bytes([255]) + b"synthetic-private-content")
    with pytest.raises(LegacySourceError) as caught:
        load_legacy_source(tmp_path, "snapshot")
    assert caught.value.code == "invalid_sql_encoding"
    assert "synthetic-private-content" not in str(caught.value)
