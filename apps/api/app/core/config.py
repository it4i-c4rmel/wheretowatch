from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent.parent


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

    # TMDB
    tmdb_api_read_token: SecretStr | None = None
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    tmdb_image_base_url: str = "https://image.tmdb.org/t/p"
    tmdb_timeout_seconds: float = 5.0
    tmdb_max_retries: int = 2

    database_url: str = "postgresql+asyncpg://wtw:wtw@localhost:5432/wheretowatch"
    redis_url: str = "redis://localhost:6379/0"
    # Nightly catalog sync (`python -m app.catalog schedule`): local time and time zone.
    catalog_sync_time: str = "04:30"
    catalog_sync_timezone: str = "Asia/Jerusalem"

    # Comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:3000"

    # Requests per client per minute on /v1/*. 0 disables rate limiting.
    rate_limit_per_minute: int = 120

    # Anonymous usage analytics (POST /v1/events). Raw events are deleted after this many
    # days; daily rollups are kept.
    analytics_enabled: bool = True
    analytics_retention_days: int = 90
    # Key for the admin-only stats endpoints (header X-Admin-Key). Unset: they answer 401.
    analytics_admin_key: SecretStr | None = None

    countries_file: Path = APP_DIR / "config" / "countries.yaml"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def tmdb_token(self) -> str | None:
        if self.tmdb_api_read_token is None:
            return None
        return self.tmdb_api_read_token.get_secret_value() or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
