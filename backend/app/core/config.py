"""Application configuration loaded from environment variables.

Every secret / environment-specific value comes from the environment (or a
local .env file). Nothing sensitive is hardcoded.
"""
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SENTINEL"
    environment: str = Field(default="development", description="development | test | production")
    debug: bool = False

    database_url: str = "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel"
    redis_url: str | None = "redis://localhost:6379/0"

    # JWT / auth
    jwt_secret: str = Field(default="change-me-in-env", min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_secure: bool = False  # set True behind HTTPS in production

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate limits (requests per window)
    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 60
    ingest_rate_limit: int = 120
    ingest_rate_window_seconds: int = 60

    demo_mode_enabled: bool = True

    # Public address of the web app, used to build links in emails.
    public_app_url: str = "http://localhost:8080"

    # Outgoing email (password reset). Leave SMTP_HOST empty in development:
    # the reset link is then written to the server log instead of being emailed.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "SENTINEL <no-reply@localhost>"
    smtp_starttls: bool = True
    password_reset_minutes: int = 30

    @model_validator(mode="after")
    def _refuse_unsafe_production(self) -> "Settings":
        # Fail fast instead of running production with a guessable signing key.
        if self.environment == "production":
            if self.jwt_secret.startswith(("change-me", "dev-only")) or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a random value of at least 32 characters in production "
                                 "(e.g. `python -c \"import secrets; print(secrets.token_urlsafe(48))\"`)")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
