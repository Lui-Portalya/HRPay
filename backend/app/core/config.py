from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-insecure-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HRPAY_", env_file=".env", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = "sqlite:///./.data/hrpay.db"
    secret_key: str = _DEV_SECRET

    access_token_minutes: int = 15
    platform_session_minutes: int = 30  # platform console sessions are short and not refreshable
    refresh_token_days: int = 14
    cookie_secure: bool = False
    invite_ttl_days: int = 7
    reset_ttl_minutes: int = 60
    login_max_attempts: int = 5
    login_window_seconds: int = 900

    # Field-level encryption for sensitive HR data (CURP, RFC, NSS, CLABE, salaries).
    # Comma-separated Fernet keys; the first encrypts, all can decrypt (rotation).
    # Empty is allowed outside production: a key is derived from secret_key (dev/test only).
    encryption_keys: str = ""
    blind_index_key: str = ""

    storage_dir: str = "./.data/files"
    max_upload_bytes: int = 10 * 1024 * 1024

    # Offline-friendly: there is no email provider yet, so invite/reset links can be
    # returned in API responses (development, tests, e2e only).
    expose_links: bool = False
    web_base_url: str = "http://localhost:3000"

    @model_validator(mode="after")
    def _check_production(self) -> "Settings":
        if self.env == "production":
            if self.secret_key == _DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("HRPAY_SECRET_KEY must be set to a strong value in production")
            if self.expose_links:
                raise ValueError("HRPAY_EXPOSE_LINKS must be false in production")
            if not self.encryption_keys:
                raise ValueError("HRPAY_ENCRYPTION_KEYS must be set in production")
            if not self.cookie_secure:
                raise ValueError("HRPAY_COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
