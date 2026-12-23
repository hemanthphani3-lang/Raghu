"""Environment-based application configuration for PRAVAH."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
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
        populate_by_name=True,
        extra="ignore",
    )

    app_name: str = Field(default="PRAVAH API", min_length=1, max_length=100)
    app_version: str = Field(default="0.1.0", min_length=1, max_length=32)
    environment: EnvironmentType = Field(
        default="development",
        validation_alias=AliasChoices("app_env", "environment"),
    )
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    log_level: LogLevelType = "INFO"
    log_format: LogFormatType = "json"

    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ]
    )
    cors_allow_origin_regex: str | None = Field(default=None)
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
    supabase_secret_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None

    # Supabase Storage configuration
    supabase_storage_incident_bucket: str = Field(
        default="pravah-incident-media", min_length=3, max_length=63
    )
    supabase_storage_document_bucket: str = Field(
        default="pravah-incident-documents", min_length=3, max_length=63
    )
    storage_max_file_size_bytes: int = Field(
        default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024
    )
    storage_signed_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    storage_allowed_image_mime_types: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["image/jpeg", "image/png", "image/webp"]
    )
    storage_allowed_document_mime_types: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["application/pdf", "text/plain", "application/json"]
    )

    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)

    # Phase 2 Multimodal LLM Intelligence Engine (Groq primary with key-pool & Gemini fallback)
    llm_provider: Literal["auto", "groq", "gemini", "mock"] = "auto"
    groq_api_key: SecretStr | None = None
    groq_api_keys: SecretStr | None = None
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1", min_length=1, max_length=200)
    groq_model: str = Field(default="qwen/qwen3.8-27b", min_length=1, max_length=120)
    groq_text_fallback_model: str = Field(default="openai/gpt-oss-120b", min_length=1, max_length=120)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-2.5-flash", min_length=1, max_length=100)
    llm_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # Phase 2 Ingestion Rate Limiting, Clustering, and Push Status
    report_rate_limit_max_requests: int = Field(default=15, ge=1, le=500)
    report_rate_limit_window_seconds: int = Field(default=60, ge=5, le=3600)
    default_st_dbscan_min_pts: int = Field(default=2, ge=1, le=20)
    push_notifications_enabled: bool = False

    # Phase 3 OSRM Road Routing, MCDA Urgency & CP-SAT Solver Settings
    osrm_base_url: str | None = Field(default="https://router.project-osrm.org")
    osrm_profile: str = Field(default="driving", min_length=1, max_length=32)
    osrm_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    osrm_max_travel_seconds: int = Field(default=3600, ge=60, le=28800)
    mcda_default_waiting_ref_minutes: float = Field(default=60.0, gt=0.0, le=1440.0)
    allocation_solver_time_limit_seconds: float = Field(default=10.0, ge=0.5, le=60.0)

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

    @field_validator(
        "cors_allowed_origins",
        "cors_allow_methods",
        "cors_allow_headers",
        "storage_allowed_image_mime_types",
        "storage_allowed_document_mime_types",
        mode="before",
    )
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

    @field_validator("supabase_url", "osrm_base_url", "groq_base_url", mode="before")
    @classmethod
    def _validate_http_url(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().rstrip("/")
        if not cleaned:
            return None
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("URL setting must start with 'https://' or 'http://'.")
        return cleaned

    @field_validator(
        "supabase_anon_key",
        "supabase_publishable_key",
        "supabase_secret_key",
        "supabase_service_role_key",
        "supabase_jwt_secret",
        "groq_api_key",
        "groq_api_keys",
        "gemini_api_key",
        mode="before",
    )
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, list):
            joined = ",".join(str(v).strip() for v in value if str(v).strip())
            return joined if joined else None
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
    def effective_supabase_client_key(self) -> str | None:
        """Return configured publishable or anon client key."""
        for candidate in (self.supabase_publishable_key, self.supabase_anon_key):
            if candidate and candidate.get_secret_value().strip():
                return candidate.get_secret_value().strip()
        return None

    @property
    def effective_supabase_secret_key(self) -> str | None:
        """Return configured server-only secret or service_role key."""
        for candidate in (self.supabase_secret_key, self.supabase_service_role_key):
            if candidate and candidate.get_secret_value().strip():
                return candidate.get_secret_value().strip()
        return None

    @property
    def is_database_configured(self) -> bool:
        """Return True only when a non-empty PostgreSQL connection URL is set."""
        return bool(self.database_url and self.database_url.get_secret_value().strip())

    @property
    def is_supabase_configured(self) -> bool:
        """Return True when Supabase URL and at least one client/server key are configured."""
        return bool(
            self.supabase_url
            and (self.effective_supabase_client_key or self.effective_supabase_secret_key)
        )

    @property
    def effective_groq_api_keys(self) -> list[str]:
        """Return ordered unique Groq API keys from GROQ_API_KEY and GROQ_API_KEYS."""
        candidates: list[str] = []
        if self.groq_api_key and self.groq_api_key.get_secret_value().strip():
            candidates.append(self.groq_api_key.get_secret_value().strip())
        if self.groq_api_keys and self.groq_api_keys.get_secret_value().strip():
            raw = self.groq_api_keys.get_secret_value().strip()
            parsed: list[str]
            if raw.startswith("["):
                try:
                    loaded = json.loads(raw)
                    parsed = [str(x).strip() for x in loaded] if isinstance(loaded, list) else []
                except json.JSONDecodeError:
                    parsed = [item.strip() for item in raw.replace("\n", ",").split(",")]
            else:
                parsed = [item.strip() for item in raw.replace("\n", ",").replace(" ", ",").split(",")]
            candidates.extend(k for k in parsed if k)
        return list(dict.fromkeys(candidates))

    @property
    def effective_gemini_api_key(self) -> str | None:
        if self.gemini_api_key and self.gemini_api_key.get_secret_value().strip():
            return self.gemini_api_key.get_secret_value().strip()
        return None

    @property
    def is_real_llm_configured(self) -> bool:
        return self.llm_provider != "mock" and bool(
            self.effective_groq_api_keys or self.effective_gemini_api_key
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
