"""安全配置；所有默认路径独立于启动工作目录。"""

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / "backend" / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JOYFIT_",
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="forbid",
        hide_input_in_errors=True,
        validate_default=True,
    )

    jwt_secret: SecretStr = Field(repr=False)
    jwt_ttl_seconds: int = Field(default=86400, ge=60, le=604800)
    jwt_issuer: str = Field(default="joyfit", min_length=1, max_length=128)
    jwt_audience: str = Field(default="joyfit-api", min_length=1, max_length=128)
    auth_login_rate_limit: int = Field(default=10, ge=1, le=1000)
    auth_login_rate_window_seconds: int = Field(default=300, ge=1, le=86400)
    auth_register_rate_limit: int = Field(default=5, ge=1, le=1000)
    auth_register_rate_window_seconds: int = Field(default=3600, ge=1, le=86400)
    upload_daily_limit: int = Field(default=50, ge=1, le=10000)
    upload_max_bytes: int = Field(default=1024**3, ge=1, le=1024**4)
    upload_max_files: int = Field(default=20000, ge=1, le=1000000)
    upload_lock_timeout_seconds: float = Field(default=5, gt=0, le=30)
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    runtime_dir: Path = PROJECT_ROOT / "runtime"
    cors_origins: list[str] = Field(default_factory=list)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("jwt_secret")
    @classmethod
    def reject_weak_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        weak_markers = (
            "changeme",
            "change-me",
            "replace",
            "example",
            "password",
            "your-secret",
            "development",
            "test-secret",
        )
        if (
            len(secret.encode("utf-8")) < 32
            or len(set(secret)) < 12
            or secret != secret.strip()
            or any(marker in secret.casefold() for marker in weak_markers)
        ):
            raise ValueError("JWT 密钥无效；请使用至少 32 随机字节生成新密钥")
        return value

    @field_validator("cors_origins")
    @classmethod
    def explicit_origins_only(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            parts = urlsplit(origin)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.netloc
                or not parts.hostname
                or (parts.port is not None and not 1 <= parts.port <= 65535)
                or parts.netloc.endswith(":")
                or any(character.isspace() for character in origin)
                or parts.username is not None
                or parts.password is not None
                or parts.path
                or parts.query
                or parts.fragment
                or "*" in origin
            ):
                raise ValueError("CORS 必须是明确的 http/https 来源，不含路径、凭据或通配符")
        return list(dict.fromkeys(origins))

    @model_validator(mode="after")
    def anchor_runtime(self) -> Self:
        path = self.runtime_dir.expanduser()
        self.runtime_dir = (
            (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path.resolve()
        )
        return self

    @property
    def database_path(self) -> Path:
        return self.runtime_dir / "data" / "joyfit.db"

    @property
    def avatar_dir(self) -> Path:
        return self.runtime_dir / "uploads" / "avatar"

    def create_runtime_directories(self) -> None:
        for directory in (
            self.database_path.parent,
            self.avatar_dir,
            self.runtime_dir / "logs",
            self.runtime_dir / "backups",
        ):
            directory.mkdir(parents=True, exist_ok=True)
