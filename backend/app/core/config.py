from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Read from the environment, then from the repo-root .env for runs outside Docker."""

    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5442
    postgres_user: str = "sales"
    postgres_password: SecretStr
    postgres_db: str = "sales_intel"

    redis_url: str = "redis://localhost:6389/0"

    s3_endpoint_url: str = "http://localhost:9100"
    s3_access_key: str
    s3_secret_key: SecretStr
    s3_bucket: str = "call-audio"

    jwt_secret: SecretStr
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    login_rate_limit: str = "5/minute"

    cors_origins: list[str] = ["http://localhost:5173"]

    max_upload_mb: int = 100
    min_call_seconds: float = 30
    max_call_seconds: float = 90 * 60
    audio_retention_days: int = 90
    transcript_retention_days: int = 365
    consent_notice_version: str = "v1"
    min_calls_for_ranking: int = 20

    # Per-call scratch files (normalized audio, context.json). WORK_DIR in Docker.
    work_dir: Path = Path(__file__).resolve().parents[3] / "data" / "work"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
