from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    DATABASE_URL: str
    APP_ENV: Literal["development", "test", "production"] = "development"

    JWT_SECRET_KEY: str = Field(min_length=64)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=20, gt=0, le=60)
    JWT_ISSUER: str = "dajis-api"
    JWT_AUDIENCE: str = "dajis-client"

    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=90)
    REFRESH_COOKIE_SECURE: bool = False
    UPLOAD_STORAGE_DIR: Path = PROJECT_ROOT / "var" / "uploads"
    BACKUP_STORAGE_DIR: Path = PROJECT_ROOT / "var" / "backups"
    UPLOAD_RETENTION_DAYS: int = Field(default=30, ge=1, le=3650)

    # Security & CORS configuration
    CORS_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174"
    API_RATE_LIMIT_PER_MINUTE: int = Field(default=240, ge=20, le=10000)

    # Local-only AI inference configuration (optional)
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen3.5:4b"
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=180, ge=15, le=600)
    ASSISTANT_RATE_LIMIT_PER_MINUTE: int = Field(default=10, ge=1, le=1000)
    ASSISTANT_RATE_LIMIT_PER_HOUR: int = Field(default=60, ge=1, le=10000)
    SENTIMENT_PROMPT_VERSION: str = "v1"

    # Optional external AI provider key (never mandatory)
    EXTERNAL_AI_API_KEY: str | None = None
    EXTERNAL_AI_BASE_URL: str | None = None
    EXTERNAL_AI_MODEL: str | None = None

    # Optional credential encryption key override (falls back to HKDF from JWT_SECRET_KEY)
    CREDENTIAL_ENCRYPTION_KEY: str | None = None

    # Proactive monitoring worker configuration
    ENABLE_MONITORING_WORKER: bool = False
    MONITORING_INTERVAL_SECONDS: int = Field(default=900, ge=60, le=86400)

    # Optional SMTP email notifications
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    EMAIL_FROM: str | None = None
    SMTP_USE_TLS: bool = True
    PUBLIC_APP_URL: str = "http://localhost:5173"

    # Optional external competitor discovery provider
    ENABLE_OSM_DISCOVERY: bool = True
    OSM_OVERPASS_URL: str = "https://overpass-api.de/api/interpreter"
    OSM_NOMINATIM_URL: str = "https://nominatim.openstreetmap.org/search"

    # Optional voice provider overrides (local/browser speech is default)
    VOICE_STT_PROVIDER: str = "browser_web_speech"
    VOICE_TTS_PROVIDER: str = "browser_speech_synthesis"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_cookie_security(self):
        url = urlsplit(self.PUBLIC_APP_URL)
        if self.SMTP_HOST and self.SMTP_HOST.strip().casefold() == "smtp.gmail.com" and not self.SMTP_USE_TLS:
            raise ValueError("Gmail SMTP requires SMTP_USE_TLS=true.")
        if self.APP_ENV == "production":
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("Production PUBLIC_APP_URL must be a valid HTTPS URL.")
            if not self.REFRESH_COOKIE_SECURE:
                raise ValueError("Production REFRESH_COOKIE_SECURE must be true.")
            if self.SMTP_HOST and not self.SMTP_USE_TLS:
                raise ValueError("Production SMTP_USE_TLS must be true when SMTP is configured.")
        elif not self.REFRESH_COOKIE_SECURE and (
            url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "::1")
        ):
            raise ValueError("Insecure refresh cookies require a local HTTP PUBLIC_APP_URL.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
