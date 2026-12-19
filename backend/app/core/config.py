from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    DATABASE_URL: str

    JWT_SECRET_KEY: str = Field(min_length=64)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=20, gt=0, le=60)
    JWT_ISSUER: str = "dajis-api"
    JWT_AUDIENCE: str = "dajis-client"

    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=90)
    REFRESH_COOKIE_SECURE: bool = False
    UPLOAD_STORAGE_DIR: Path = PROJECT_ROOT / "var" / "uploads"
    UPLOAD_RETENTION_DAYS: int = Field(default=30, ge=1, le=3650)

    # Local-only AI inference configuration.
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen3.5:4b"
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=180, ge=15, le=600)
    ASSISTANT_RATE_LIMIT_PER_MINUTE: int = Field(default=10, ge=1, le=1000)
    ASSISTANT_RATE_LIMIT_PER_HOUR: int = Field(default=60, ge=1, le=10000)
    SENTIMENT_PROMPT_VERSION: str = "v1"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
