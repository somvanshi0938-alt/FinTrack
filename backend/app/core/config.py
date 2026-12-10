"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    """Centralized configuration for FinTrackK backend."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "FinTrackK"
    APP_ENV: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "fintrackk-local-dev-secret-key-change-in-production-32bytes"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    DEFAULT_CURRENCY: str = "INR"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'fintrackk_local.db').as_posix()}"
    REDIS_URL: str = "redis://localhost:6380/0"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_UPLOAD_SIZE_MB: int = 5
    ML_ARTIFACT_DIR: str = str(ROOT_DIR / "ml" / "artifacts")
    CATEGORIZER_CONFIDENCE_THRESHOLD: float = 0.55
    RATE_LIMIT_PER_MINUTE: int = 120

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("MAX_UPLOAD_SIZE_MB")
    @classmethod
    def validate_upload_size(cls, v: int) -> int:
        if v < 1 or v > 50:
            raise ValueError("MAX_UPLOAD_SIZE_MB must be between 1 and 50")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
