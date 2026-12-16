from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables (and .env files in dev)."""

    model_config = SettingsConfigDict(
        # Repo-root .env when running from apps/api, then a local override.
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    service_name: str = "wheretowatch-api"
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"

    tmdb_api_read_token: SecretStr | None = None

    database_url: str = "postgresql+asyncpg://wtw:wtw@localhost:5432/wheretowatch"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
