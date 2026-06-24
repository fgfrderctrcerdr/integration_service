"""
Single source of truth for runtime configuration.

Read everything once at process start, validate, expose as `settings`.
No more `os.getenv(...)` scattered across modules.
"""
from __future__ import annotations

import secrets
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Environment / runtime ---------------------------------------
    env: Literal["development", "production", "prod", "test"] = Field(
        default="development", alias="ENV"
    )
    port: int = Field(default=8000, alias="PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # ---- Database -----------------------------------------------------
    database_url: str = Field(default="", alias="DATABASE_URL")

    # ---- Auth ---------------------------------------------------------
    jwt_secret: str = Field(default="", alias="JWT_SECRET")
    # 8 hours covers a normal working day, so an admin who logs in at 9 AM
    # doesn't get kicked mid-task at 10 AM. Override with the env var if you
    # want a stricter policy.
    jwt_expire_hours: int = Field(default=8, alias="JWT_EXPIRE_HOURS")
    jwt_pwd_change_expire_min: int = Field(default=10, alias="JWT_PWD_CHANGE_EXPIRE_MIN")
    min_password_len: int = Field(default=8, alias="MIN_PASSWORD_LEN")

    # ---- Initial admin bootstrap (only on empty DB) ------------------
    admin_username: str = Field(default="", alias="ADMIN_USERNAME")
    admin_password: str = Field(default="", alias="ADMIN_PASSWORD")
    admin_email: str = Field(default="", alias="ADMIN_EMAIL")

    # ---- Upload / matching limits -----------------------------------
    max_photo_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_PHOTO_BYTES")
    max_photos_per_request: int = Field(default=5000, alias="MAX_PHOTOS_PER_REQUEST")
    max_excel_bytes: int = Field(default=20 * 1024 * 1024, alias="MAX_EXCEL_BYTES")
    max_zip_bytes: int = Field(default=500 * 1024 * 1024, alias="MAX_ZIP_BYTES")
    max_zip_uncompressed: int = Field(default=2 * 1024 * 1024 * 1024, alias="MAX_ZIP_UNCOMPRESSED")
    max_files_in_zip: int = Field(default=20000, alias="MAX_FILES_IN_ZIP")
    max_nested_zip_depth: int = Field(default=3, alias="MAX_NESTED_ZIP_DEPTH")
    upload_concurrency: int = Field(default=20, alias="UPLOAD_CONCURRENCY")

    # ---- Image normalisation ----------------------------------------
    image_max_dimension: int = Field(default=1600, alias="IMAGE_MAX_DIMENSION")
    image_jpeg_quality: int = Field(default=88, alias="IMAGE_JPEG_QUALITY")

    # ---- Observability -----------------------------------------------
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")
    sentry_traces_sample_rate: float = Field(default=0.0, alias="SENTRY_TRACES_SAMPLE_RATE")
    sentry_environment: str = Field(default="", alias="SENTRY_ENVIRONMENT")

    # ---- Caching -----------------------------------------------------
    auth_me_cache_ttl_seconds: int = Field(default=30, alias="AUTH_ME_CACHE_TTL")

    # ---- Computed properties ----------------------------------------
    @property
    def is_production(self) -> bool:
        return self.env in ("production", "prod")

    @property
    def base_dir(self) -> Path:
        return Path(__file__).resolve().parent.parent

    @property
    def storage_dir(self) -> Path:
        return self.base_dir / "storage"

    @property
    def users_dir(self) -> Path:
        return self.storage_dir / "users"

    @property
    def google_service_account_file(self) -> Path:
        return self.base_dir / "backend" / "drive.json"

    # ---- Validators / fail-safes ------------------------------------
    @field_validator("jwt_secret")
    @classmethod
    def _check_jwt_secret(cls, v: str) -> str:
        # We can't enforce here easily because env may legitimately be empty
        # in tests / dev. The actual fail-fast lives in resolve_jwt_secret().
        return v

    def resolve_jwt_secret(self) -> str:
        if self.jwt_secret:
            return self.jwt_secret
        if self.is_production:
            print(
                "FATAL: JWT_SECRET must be set in production. "
                "Generate via `python -c \"import secrets;print(secrets.token_urlsafe(64))\"`",
                file=sys.stderr, flush=True,
            )
            raise RuntimeError("JWT_SECRET environment variable is required in production")
        # Dev fallback. Per-process so old tokens are invalidated on restart.
        fallback = secrets.token_urlsafe(48)
        print(
            "[settings] WARNING: JWT_SECRET not set. Generated per-process secret. "
            "Tokens will not survive a restart.",
            flush=True,
        )
        return fallback

    def ensure_storage_dirs(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.users_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.ensure_storage_dirs()
    return s


settings = get_settings()
