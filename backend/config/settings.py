from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# ============================================================
# Deterministic locations
#
# Derived from this file's own location, never from the
# current working directory:
#   backend/config/settings.py -> backend/ -> repository root
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parent.parent

PROJECT_ROOT = BACKEND_DIR.parent

ENV_FILE = BACKEND_DIR / ".env"


def resolve_path(
    value: str | Path,
) -> str:

    """
    Return an absolute, normalized path.

    Relative values keep working and are anchored to the
    backend directory, so `WORKSPACE=workspace` resolves to
    <repo>/backend/workspace regardless of the directory the
    process was started from.
    """

    path = Path(value).expanduser()

    if not path.is_absolute():

        path = BACKEND_DIR / path

    return str(path.resolve())


class Settings(BaseSettings):

    OLLAMA_HOST: str = "http://localhost:11434"

    DEFAULT_MODEL: str = "qwen3:8b"

    PLANNER_MODEL: str = "qwen3:8b"

    CODER_MODEL: str = "qwen2.5-coder:7b"

    REVIEWER_MODEL: str = "qwen3:8b"

    EXECUTOR_MODEL: str = "qwen3:8b"

    FIXER_MODEL: str = "qwen2.5-coder:7b"

    EMBEDDING_MODEL: str = "nomic-embed-text"

    WORKSPACE: str = Field(
        default="workspace",
        validate_default=True,
    )

    CHROMA_DIR: str = Field(
        default="memory/chroma_db",
        validate_default=True,
    )

    LOG_LEVEL: str = "INFO"

    FASTAPI_PORT: int = 8000

    FRONTEND_PORT: int = 5173

    STREAMING: bool = True

    MAX_RETRIES: int = 3

    REQUEST_TIMEOUT: int = 120

    # ---------------------------------------------------------
    # SSE keep-alive interval
    #
    # Local Ollama agents (Planner, Coder, Executor, Reviewer)
    # routinely run for tens of seconds without emitting an event.
    # Without a keep-alive in that window the socket looks idle to
    # intermediaries and to any client idle timer, which is what
    # produced "SSE read timed out" and a retry that started a
    # duplicate workflow.
    #
    # Emitted as an SSE comment (`: keep-alive`), never as a data
    # frame, so it can never be mistaken for agent progress.
    # ---------------------------------------------------------

    SSE_HEARTBEAT_INTERVAL: float = 12.0

    PLANNER_TEMPERATURE: float = 0.1

    CODER_TEMPERATURE: float = 0.3

    REVIEWER_TEMPERATURE: float = 0.0

    EXECUTOR_TEMPERATURE: float = 0.2

    # ---------------------------------------------------------
    # CORS
    # ---------------------------------------------------------
    # Comma-separated list of allowed origins. Defaults to the local
    # React dev server. Never "*" in production.
    # ---------------------------------------------------------

    ALLOWED_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"

    # ---------------------------------------------------------
    # Personal assistant database (SQLite for local dev, PostgreSQL
    # compatible via SQLAlchemy URL). Kept physically separate from
    # ChromaDB project memory.
    # ---------------------------------------------------------

    ASSISTANT_DB_PATH: str = "memory/assistant.sqlite"

    # ---------------------------------------------------------
    # Comma-separated identities that hold the full assistant tool
    # permission set. Development default is the dev identity only;
    # Phase 7 replaces this with real per-user grants.
    # ---------------------------------------------------------

    ASSISTANT_OWNER_IDS: str = "dev-user"

    # ---------------------------------------------------------
    # Reminders. ASSISTANT_DEFAULT_TIMEZONE is a development
    # default used only when a reminder (or user profile, once
    # user profiles exist) carries no explicit timezone; it is
    # never a universal production assumption.
    # ---------------------------------------------------------

    ASSISTANT_DEFAULT_TIMEZONE: str = "Asia/Kolkata"

    ASSISTANT_SCHEDULER_ENABLED: bool = True

    ASSISTANT_SCHEDULER_INTERVAL_SECONDS: float = 30.0

    # ---------------------------------------------------------
    # Authentication (Phase 4B.1)
    #
    # When AUTH_REQUIRED is true, all protected endpoints require a
    # valid JWT Bearer token; the X-User-Id header is ignored.
    # When false (development default), X-User-Id header is trusted
    # with a dev-user fallback for backward compatibility.
    # Never enable insecure header-based identity in production.
    # ---------------------------------------------------------

    AUTH_REQUIRED: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_AUTH_REQUIRED",
    )

    TEST_MODE: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_TEST_MODE",
    )

    # ---------------------------------------------------------
    # Email / SMTP (Phase 4B.2)
    #
    # Used for password reset and email verification. Credentials must
    # come from environment variables — never hardcoded.
    # ---------------------------------------------------------

    SMTP_HOST: str = Field(
        default="",
        validation_alias="LOQAI_SMTP_HOST",
    )
    SMTP_PORT: int = Field(
        default=587,
        validation_alias="LOQAI_SMTP_PORT",
    )
    SMTP_USER: str = Field(
        default="",
        validation_alias="LOQAI_SMTP_USER",
    )
    SMTP_PASSWORD: str = Field(
        default="",
        validation_alias="LOQAI_SMTP_PASSWORD",
    )
    SMTP_FROM_EMAIL: str = Field(
        default="noreply@loq.local",
        validation_alias="LOQAI_SMTP_FROM_EMAIL",
    )
    SMTP_FROM_NAME: str = Field(
        default="LOQ",
        validation_alias="LOQAI_SMTP_FROM_NAME",
    )
    SMTP_USE_TLS: bool = Field(
        default=True,
        validation_alias="LOQAI_SMTP_USE_TLS",
    )

    # Email verification link expiry (minutes).
    EMAIL_VERIFICATION_EXPIRY_MINUTES: int = Field(
        default=60,
        validation_alias="LOQAI_EMAIL_VERIFICATION_EXPIRY_MINUTES",
    )

    # Password reset link expiry (minutes).
    PASSWORD_RESET_EXPIRY_MINUTES: int = Field(
        default=30,
        validation_alias="LOQAI_PASSWORD_RESET_EXPIRY_MINUTES",
    )

    # Refresh token expiry (days).
    REFRESH_TOKEN_EXPIRY_DAYS: int = Field(
        default=7,
        validation_alias="LOQAI_REFRESH_TOKEN_EXPIRY_DAYS",
    )

    # Access token expiry (minutes).
    ACCESS_TOKEN_EXPIRY_MINUTES: int = Field(
        default=60,
        validation_alias="LOQAI_ACCESS_TOKEN_EXPIRY_MINUTES",
    )

    # Rate limiting: max requests per window per identifier.
    RATE_LIMIT_REQUESTS: int = Field(
        default=30,
        validation_alias="LOQAI_RATE_LIMIT_REQUESTS",
    )
    RATE_LIMIT_WINDOW_SECONDS: int = Field(
        default=60,
        validation_alias="LOQAI_RATE_LIMIT_WINDOW_SECONDS",
    )

    # Rate limiting strictly enforced on auth endpoints when true.
    RATE_LIMIT_AUTH_ENDPOINTS: bool = Field(
        default=True,
        validation_alias="LOQAI_RATE_LIMIT_AUTH_ENDPOINTS",
    )

    @field_validator(
        "WORKSPACE",
        "CHROMA_DIR",
        mode="after",
    )
    @classmethod
    def _make_absolute(
        cls,
        value: str,
    ) -> str:

        return resolve_path(value)

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()
