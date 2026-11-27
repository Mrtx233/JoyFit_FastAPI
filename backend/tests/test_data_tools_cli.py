"""本地CLI默认只预检、显式环境口令、私有报告与目标目录护栏。"""

import json
from pathlib import Path

import pytest

from app import data_tools
from app.data_migration.sources import CSV_FILES


@pytest.fixture
def cli_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(data_tools, "PROJECT_ROOT", tmp_path)
    return tmp_path


def csv_source(root: Path) -> Path:
    source = root / "old-source"
    for filename in CSV_FILES:
        path = source / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return source


def legacy_arguments(root: Path) -> list[str]:
    return [
        "import-legacy",
        "--source-root",
        str(csv_source(root)),
        "--mode",
        "csv",
        "--source-timezone",
        "Asia/Shanghai",
        "--report",
        "runtime/reports/test.json",
    ]


def test_missing_password_refuses_before_creating_database(
    cli_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("JOYFIT_DEMO_PASSWORD", raising=False)
    assert (
        data_tools.main(["init-demo", "--database", "runtime/demo/data/joyfit.db", "--create"]) == 2
    )
    assert "JOYFIT_DEMO_PASSWORD" in capsys.readouterr().out
    assert not (cli_root / "runtime/demo/data/joyfit.db").exists()


def test_default_dry_run_writes_only_private_report(
    cli_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert data_tools.main(legacy_arguments(cli_root)) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["operation"] == "dry-run"
    assert not summary["completeSnapshot"]
    assert not list(cli_root.rglob("*.db"))
    report = json.loads((cli_root / "runtime/reports/test.json").read_text(encoding="utf-8"))
    assert report["warnings"][0]["code"] == "csv_partial_source"


@pytest.mark.parametrize(
    "arguments",
    [
        ["--execute"],
        ["--target", "runtime/imports/test.db"],
        ["--allow-partial"],
        ["--execute", "--target", "runtime/data/joyfit.db"],
        ["--execute", "--target", "elsewhere.db"],
    ],
)
def test_inconsistent_or_nonisolated_execute_is_rejected(
    cli_root: Path,
    arguments: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert data_tools.main(legacy_arguments(cli_root) + arguments) == 2
    assert "error" in json.loads(capsys.readouterr().out)
    assert not list(cli_root.rglob("*.db"))


def test_report_outside_private_directory_is_rejected(
    cli_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    arguments = legacy_arguments(cli_root)
    arguments[-1] = "docs/public-report.json"
    assert data_tools.main(arguments) == 2
    assert "report_requires_private_directory" in capsys.readouterr().out
    assert not (cli_root / "docs/public-report.json").exists()


def test_existing_report_is_not_overwritten(cli_root: Path) -> None:
    path = cli_root / "runtime/reports/test.json"
    path.parent.mkdir(parents=True)
    path.write_text("protected", encoding="utf-8")
    assert data_tools.main(legacy_arguments(cli_root)) == 2
    assert path.read_text(encoding="utf-8") == "protected"


def test_explicit_partial_import_and_repeat_refusal(cli_root: Path) -> None:
    arguments = legacy_arguments(cli_root) + [
        "--execute",
        "--target",
        "runtime/imports/isolated.db",
        "--allow-partial",
    ]
    assert data_tools.main(arguments) == 0
    target = cli_root / "runtime/imports/isolated.db"
    before = target.read_bytes()
    arguments[arguments.index("--report") + 1] = "runtime/reports/second.json"
    assert data_tools.main(arguments) == 2
    assert target.read_bytes() == before


def test_invalid_source_error_does_not_print_source_values(
    cli_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    arguments = legacy_arguments(cli_root)
    source = Path(arguments[2]) / "JoyFit_Sql_Csv/sys_user.csv"
    source.write_text("sensitive-value", encoding="utf-8")
    assert data_tools.main(arguments) == 2
    output = capsys.readouterr().out
    assert "sensitive-value" not in output
    assert "csv_column_count_mismatch" in output
