from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_script_path() -> Path:
    return Path(__file__).resolve().parents[2] / "scripts" / "default_outbound.yaml"


def _default_checkpoint_path() -> Path:
    root = Path(__file__).resolve().parents[2] / "data"
    root.mkdir(parents=True, exist_ok=True)
    return root / "checkpoints.sqlite3"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SALES_BOT_", env_file=".env", extra="ignore")

    script_path: Path = Field(default_factory=_default_script_path)
    checkpoint_path: Path = Field(default_factory=_default_checkpoint_path)
    checkpoint_backend: Literal["sqlite", "memory"] = Field(
        default="sqlite",
        description="sqlite uses AsyncSqliteSaver; memory is for tests/dev.",
    )

    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY", "SALES_BOT_OPENAI_API_KEY"),
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("OPENAI_MODEL", "SALES_BOT_OPENAI_MODEL"),
    )

    tool_max_retries: int = Field(default=2, ge=0, le=10)
    tool_timeout_s: float = Field(default=5.0, gt=0, le=120)
    tool_retry_backoff_ms: float = Field(default=50.0, ge=0, le=5000)

    transcript_max_messages: int = Field(default=24, ge=4, le=200)
    memory_turn_pairs: int = Field(default=8, ge=1, le=50)
    memory_snippet_max_chars: int = Field(default=240, ge=32, le=2000)
    memory_summary_max_chars: int = Field(default=4000, ge=256, le=32000)
    memory_summary_user_chars: int = Field(default=120, ge=16, le=500)

    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=False)

    langsmith_tracing: bool = Field(default=False)

    @field_validator("script_path", mode="after")
    @classmethod
    def _script_path_must_be_file(cls, value: Path) -> Path:
        if value == Path(".") or value.is_dir():
            return _default_script_path()
        return value


def get_settings() -> Settings:
    return Settings()
