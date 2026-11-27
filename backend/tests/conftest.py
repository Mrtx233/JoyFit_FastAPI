import os
from pathlib import Path

import pytest

from app.core.config import Settings

# 合成测试夹具；不在应用配置中提供默认值，也不生成任何可登录业务账号。
TEST_KEY = "9kxQ4mZ2pW7vR6uN3sH8jL5cA1eF0bTd"


@pytest.fixture(autouse=True)
def isolate_configuration_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.upper().startswith("JOYFIT_"):
            monkeypatch.delenv(name)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, jwt_secret=TEST_KEY, runtime_dir=tmp_path / "runtime")
