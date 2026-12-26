from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator, model_validator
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

    # Directory for application log output. Anchored to the backend
    # directory (never CWD) so E2E/diagnostic runs can redirect logs
    # into a disposable directory without touching production logs.
    LOG_DIR: str = Field(
        default="logs",
        validate_default=True,
        validation_alias="LOQAI_LOG_DIR",
    )

    # Default Docker sandbox image. Configurable but defaults to the
    # historical image so unrelated workloads are not silently changed.
    SANDBOX_IMAGE: str = Field(
        default="python:3.12-slim",
        validation_alias="LOQAI_SANDBOX_IMAGE",
    )

    # Sandbox image used for test workloads (pytest preinstalled).
    # Built before execution; packages are never installed at runtime.
    SANDBOX_TEST_IMAGE: str = Field(
        default="loqai/sandbox-test:python3.12-pytest",
        validation_alias="LOQAI_SANDBOX_TEST_IMAGE",
    )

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

    TEST_MODE: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_TEST_MODE",
    )

    # ---------------------------------------------------------
    # Security
    #
    # Auth is enforced only when an API key is configured (or
    # REQUIRE_AUTH is set), so localhost development and the existing
    # UI keep working with no configuration. Supply
    # LOQAI_API_KEY=<secret> (and optionally LOQAI_REQUIRE_AUTH=1) to
    # protect the mutating API routes. The service is never meant to
    # be bound to a public interface.
    # ---------------------------------------------------------

    API_KEY: str = Field(
        default="",
        validation_alias="LOQAI_API_KEY",
    )

    REQUIRE_AUTH: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_REQUIRE_AUTH",
    )

    # When true, consequential/destructive routes additionally require
    # an explicit `X-LoQAI-Confirm: true` header.
    REQUIRE_CONFIRMATION: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_REQUIRE_CONFIRMATION",
    )

    # Comma-separated list. Defaults to the actual Vite dev/preview
    # origins so the UI keeps working without a wildcard.
    ALLOWED_ORIGINS: str = Field(
        default=(
            "http://127.0.0.1:5173,http://localhost:5173,"
            "http://127.0.0.1:4173,http://localhost:4173"
        ),
        validation_alias="LOQAI_ALLOWED_ORIGINS",
    )

    # ---------------------------------------------------------
    # Command execution limits
    # ---------------------------------------------------------

    COMMAND_TIMEOUT_MAX: int = 900

    COMMAND_OUTPUT_LIMIT: int = 200_000

    # Extra executables (comma separated) permitted by the command
    # policy in addition to the built-in allowlist.
    COMMAND_ALLOW_EXTRA: str = Field(
        default="",
        validation_alias="LOQAI_COMMAND_ALLOW_EXTRA",
    )

    # ---------------------------------------------------------
    # Automation tools
    #
    # Tool *execution* is opt-in. The status endpoint
    # (``GET /api/tools``) is always available so availability is
    # observable, but no terminal/browser/desktop operation can run
    # until ``LOQAI_ENABLE_TOOLS`` is set. Desktop input control is a
    # second, independent switch (``LOQAI_ENABLE_DESKTOP``) because
    # driving the user's mouse/keyboard is strictly more invasive
    # than running an allow-listed command.
    # ---------------------------------------------------------

    TOOLS_ENABLED: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_ENABLE_TOOLS",
    )

    DESKTOP_ENABLED: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_ENABLE_DESKTOP",
    )

    BROWSER_HEADLESS: bool = Field(
        default=True,
        validate_default=True,
        validation_alias="LOQAI_BROWSER_HEADLESS",
    )

    BROWSER_TIMEOUT_MS: int = 30000

    BROWSER_MAX_LINKS: int = 100

    ASSISTANT_DB_PATH: str = "memory/assistant.sqlite"
    ASSISTANT_OWNER_IDS: str = "dev-user"
    ASSISTANT_DEFAULT_TIMEZONE: str = "Asia/Kolkata"
    ASSISTANT_SCHEDULER_ENABLED: bool = True
    ASSISTANT_SCHEDULER_INTERVAL_SECONDS: float = 30.0
    TTS_SERVICE: str = "http://127.0.0.1:8001"
    # Optional Fernet key used to encrypt saved AI provider API keys. When
    # empty, a key file next to the assistant database is created and used.
    SECRETS_KEY: str = Field(default="", validation_alias="LOQAI_SECRETS_KEY")
    WAKE_WORD_MODEL_PATH: str = Field(
        default="",
        validation_alias="LOQAI_WAKE_WORD_MODEL_PATH",
    )
    WAKE_WORD_PHRASE: str = Field(
        default="Hey LOQ",
        validation_alias="LOQAI_WAKE_WORD_PHRASE",
    )
    WAKE_WORD_THRESHOLD: float = Field(
        default=0.5,
        validation_alias="LOQAI_WAKE_WORD_THRESHOLD",
    )
    WAKE_WORD_COOLDOWN_SECONDS: float = Field(
        default=5.0,
        validation_alias="LOQAI_WAKE_WORD_COOLDOWN_SECONDS",
    )
    GOOGLE_CLIENT_ID: str = Field(
        default="",
        validation_alias="GOOGLE_CLIENT_ID",
    )
    GOOGLE_CLIENT_SECRET: str = Field(
        default="",
        validation_alias="GOOGLE_CLIENT_SECRET",
    )
    GOOGLE_REDIRECT_URI: str = Field(
        default="http://127.0.0.1:8000/api/assistant/email/oauth/callback",
        validation_alias="GOOGLE_REDIRECT_URI",
    )

    AUTH_REQUIRED: bool = Field(
        default=False,
        validate_default=True,
        validation_alias="LOQAI_AUTH_REQUIRED",
    )
    JWT_SECRET: str = Field(
        default="",
        validation_alias="LOQAI_JWT_SECRET",
    )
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
    EMAIL_VERIFICATION_EXPIRY_MINUTES: int = Field(
        default=60,
        validation_alias="LOQAI_EMAIL_VERIFICATION_EXPIRY_MINUTES",
    )
    PASSWORD_RESET_EXPIRY_MINUTES: int = Field(
        default=30,
        validation_alias="LOQAI_PASSWORD_RESET_EXPIRY_MINUTES",
    )
    REFRESH_TOKEN_EXPIRY_DAYS: int = Field(
        default=7,
        validation_alias="LOQAI_REFRESH_TOKEN_EXPIRY_DAYS",
    )
    ACCESS_TOKEN_EXPIRY_MINUTES: int = Field(
        default=60,
        validation_alias="LOQAI_ACCESS_TOKEN_EXPIRY_MINUTES",
    )
    RATE_LIMIT_REQUESTS: int = Field(
        default=30,
        validation_alias="LOQAI_RATE_LIMIT_REQUESTS",
    )
    RATE_LIMIT_WINDOW_SECONDS: int = Field(
        default=60,
        validation_alias="LOQAI_RATE_LIMIT_WINDOW_SECONDS",
    )
    RATE_LIMIT_AUTH_ENDPOINTS: bool = Field(
        default=True,
        validation_alias="LOQAI_RATE_LIMIT_AUTH_ENDPOINTS",
    )
    ENABLE_LANGGRAPH_ORCHESTRATOR: bool = Field(
        default=True,
        validation_alias="LOQAI_ENABLE_LANGGRAPH_ORCHESTRATOR",
    )
    ENABLE_LANGCHAIN_ADAPTERS: bool = Field(
        default=True,
        validation_alias="LOQAI_ENABLE_LANGCHAIN_ADAPTERS",
    )
    ENABLE_MCP_SERVER: bool = Field(
        default=True,
        validation_alias="LOQAI_ENABLE_MCP_SERVER",
    )

    @property
    def auth_required(self) -> bool:

        return bool(self.API_KEY) or self.REQUIRE_AUTH

    @property
    def cors_origins(self) -> list[str]:

        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]

    @property
    def command_allow_extra(self) -> set[str]:

        return {
            name.strip().lower()
            for name in self.COMMAND_ALLOW_EXTRA.split(",")
            if name.strip()
        }

    # ---------------------------------------------------------
    # Paths must not depend on the current working directory.
    # ---------------------------------------------------------

    @field_validator(
        "WORKSPACE",
        "CHROMA_DIR",
        "LOG_DIR",
        mode="after",
    )
    @classmethod
    def _make_absolute(
        cls,
        value: str,
    ) -> str:

        return resolve_path(value)

    @model_validator(mode="after")
    def _require_jwt_secret_in_production(self) -> "Settings":

        if self.AUTH_REQUIRED and not self.JWT_SECRET:

            raise ValueError(

                "LOQAI_JWT_SECRET is required when LOQAI_AUTH_REQUIRED=true. "

                "Set it to a strong random value (at least 16 characters)."

            )

        if self.AUTH_REQUIRED and len(self.JWT_SECRET) < 16:

            raise ValueError(

                "LOQAI_JWT_SECRET must be at least 16 characters long "

                "when LOQAI_AUTH_REQUIRED=true."

            )

        return self

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()
