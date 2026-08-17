from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    OLLAMA_HOST: str
    DEFAULT_MODEL: str
    PLANNER_MODEL: str

    CODER_MODEL: str

    REVIEWER_MODEL: str

    FIXER_MODEL: str 

    EMBEDDING_MODEL: str

    WORKSPACE: str

    CHROMA_DIR: str

    LOG_LEVEL: str

    FASTAPI_PORT: int

    FRONTEND_PORT: int

    STREAMING: bool = True

    MAX_RETRIES: int = 3

    REQUEST_TIMEOUT: int = 120

    PLANNER_TEMPERATURE: float = 0.1

    CODER_TEMPERATURE: float = 0.3

    REVIEWER_TEMPERATURE: float = 0.0

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    
settings = Settings()