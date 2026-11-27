import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import ENV_FILE, PROJECT_ROOT, Settings
from tests.conftest import TEST_KEY


@pytest.mark.parametrize(
    "candidate", ["", "short", " " * 64, "a" * 64, "replace-with-your-secret-0123456789ABCDEF"]
)
def test_rejects_weak_secrets_without_echo(candidate: str) -> None:
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, jwt_secret=candidate)
    message = str(caught.value)
    assert "input_value" not in message
    if candidate:
        assert candidate not in message


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.invalid",
        "https://site.invalid/path",
        "https://user:password@site.invalid",
        "file:///tmp",
        "https://ui.example.invalid:bad",
        "https://ui.example.invalid:70000",
        "https://ui.example.invalid:0",
        "https://ui.example.invalid:",
        "https://ui example.invalid",
        "https://:443",
    ],
)
def test_rejects_non_origin_cors(origin: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret=TEST_KEY, cors_origins=[origin])


def test_paths_and_env_are_independent_of_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None, jwt_secret=TEST_KEY, runtime_dir=Path("runtime"))
    assert settings.runtime_dir == PROJECT_ROOT / "runtime"
    assert settings.database_path == PROJECT_ROOT / "runtime/data/joyfit.db"
    assert ENV_FILE == PROJECT_ROOT / "backend/.env"
    assert TEST_KEY not in repr(settings)
    assert settings.port == 8000
    assert settings.cors_origins == []


def clean_environment() -> dict[str, str]:
    environment = {
        key: value for key, value in os.environ.items() if not key.upper().startswith("JOYFIT_")
    }
    environment["PYTHONPATH"] = str(PROJECT_ROOT / "backend")
    environment["PYTHONUTF8"] = "1"
    return environment


@pytest.mark.parametrize(
    "candidate", [None, "", "short", "a" * 64, "change-me-to-a-strong-secret-0123456789"]
)
def test_normal_startup_rejects_missing_or_weak_secret(
    candidate: str | None,
    tmp_path: Path,
) -> None:
    environment = clean_environment()
    if candidate is not None:
        environment["JOYFIT_JWT_SECRET"] = candidate
    environment["JOYFIT_RUNTIME_DIR"] = str(tmp_path / "must-not-exist")
    # 禁用本地 dotenv，隔离用户可能配置的私有密钥。仍走同一个正常启动 main()。
    program = (
        "from app.core.config import Settings; Settings.model_config['env_file']=None; "
        "from app.__main__ import main; raise SystemExit(main())"
    )
    result = subprocess.run(
        [sys.executable, "-c", program],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert result.returncode == 2
    assert "配置无效" in result.stderr
    assert "input_value" not in result.stdout + result.stderr
    if candidate:
        assert candidate not in result.stdout + result.stderr
    assert not (tmp_path / "must-not-exist").exists()


def test_subprocess_paths_from_three_directories(tmp_path: Path) -> None:
    environment = clean_environment()
    environment["JOYFIT_JWT_SECRET"] = TEST_KEY
    program = (
        "import json; from app.core.config import Settings; "
        "s=Settings(_env_file=None); "
        "print(json.dumps([str(s.runtime_dir),str(s.database_path),str(s.avatar_dir)]))"
    )
    results = []
    for cwd in (PROJECT_ROOT, PROJECT_ROOT / "backend", tmp_path):
        result = subprocess.run(
            [sys.executable, "-c", program],
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=True,
        )
        results.append(json.loads(result.stdout))
    assert results[0] == results[1] == results[2]
    assert results[0][0] == str(PROJECT_ROOT / "runtime")


def test_startup_rejects_malformed_environment_without_echo(tmp_path: Path) -> None:
    environment = clean_environment()
    environment["JOYFIT_JWT_SECRET"] = TEST_KEY
    candidate = "not-json-do-not-log-79A5c2b6"
    environment["JOYFIT_CORS_ORIGINS"] = candidate
    environment["JOYFIT_RUNTIME_DIR"] = str(tmp_path / "must-not-exist")
    program = (
        "from app.core.config import Settings; Settings.model_config['env_file']=None; "
        "from app.__main__ import main; raise SystemExit(main())"
    )
    result = subprocess.run(
        [sys.executable, "-c", program],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert result.returncode == 2
    assert "配置无效" in result.stderr
    assert candidate not in result.stdout + result.stderr
    assert TEST_KEY not in result.stdout + result.stderr
    assert not (tmp_path / "must-not-exist").exists()
