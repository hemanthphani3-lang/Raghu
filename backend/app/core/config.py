"""Environment-based application configuration for PRAVAH."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]

EnvironmentType = Literal["development", "staging", "production", "test"]
LogLevelType = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormatType = Literal["json", "text"]


class Settings(BaseSettings):
    """Typed environment settings with validation for safe defaults."""

    model_config = SettingsConfigDict(
        env_file=_BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="PRAVAH API", min_length=1, max_length=100)
    app_version: str = Field(default="0.1.0", min_length=1, max_length=32)
    environment: EnvironmentType = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    log_level: LogLevelType = "INFO"
    log_format: LogFormatType = "json"

    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )
    cors_allow_credentials: bool = True
    cors_allow_methods: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )
    cors_allow_headers: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["Authorization", "Content-Type", "X-Request-ID"]
    )

    database_url: SecretStr | None = None
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_publishable_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None

    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def _validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("api_v1_prefix must start with '/'.")
        if len(cleaned) > 1 and cleaned.endswith("/"):
            raise ValueError("api_v1_prefix must not end with '/'.")
        return cleaned

    @field_validator("cors_allowed_origins", "cors_allow_methods", "cors_allow_headers", mode="before")
    @classmethod
    def _parse_string_list(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("Expected a JSON list of strings.")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        raise ValueError("Expected a list of strings or a comma-separated string.")

    @field_validator("database_url", mode="before")
    @classmethod
    def _validate_database_url(cls, value: object) -> object:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        cleaned = raw.strip()
        if not cleaned:
            return None
        if not (
            cleaned.startswith("postgresql://")
            or cleaned.startswith("postgresql+psycopg://")
        ):
            raise ValueError(
                "database_url must use the 'postgresql://' or 'postgresql+psycopg://' scheme."
            )
        return cleaned

    @field_validator("supabase_url", mode="before")
    @classmethod
    def _validate_supabase_url(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().rstrip("/")
        if not cleaned:
            return None
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("supabase_url must start with 'https://' or 'http://'.")
        return cleaned

    @field_validator(
        "supabase_anon_key",
        "supabase_publishable_key",
        "supabase_service_role_key",
        "supabase_jwt_secret",
        mode="before",
    )
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        cleaned = raw.strip()
        return cleaned if cleaned else None

    @model_validator(mode="after")
    def _validate_cross_field_rules(self) -> "Settings":
        if (
            self.environment == "production"
            and self.cors_allow_credentials
            and "*" in self.cors_allowed_origins
        ):
            raise ValueError(
                "Wildcard '*' CORS origin cannot be combined with allow_credentials=True in production."
            )
        return self

    @property
    def is_database_configured(self) -> bool:
        """Return True only when a non-empty PostgreSQL connection URL is set."""
        return bool(self.database_url and self.database_url.get_secret_value().strip())

    @property
    def is_supabase_configured(self) -> bool:
        """Return True when both Supabase URL and anon key are configured."""
        return bool(
            self.supabase_url
            and self.supabase_anon_key
            and self.supabase_anon_key.get_secret_value().strip()
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
