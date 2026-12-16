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

    cors_origins: list[str] = ["http://localhost:5173"]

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
