"""Tests for environment configuration loading and validation rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_settings_leave_database_and_supabase_unconfigured(monkeypatch) -> None:
    for var in (
        "APP_ENV",
        "ENVIRONMENT",
        "DATABASE_URL",
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_JWT_SECRET",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)
    assert settings.is_database_configured is False
    assert settings.is_supabase_configured is False
    assert settings.api_v1_prefix == "/api/v1"


def test_app_env_and_secret_key_aliases_work_cleanly(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_mask_check_value")
    settings = Settings(_env_file=None)
    assert settings.environment == "staging"
    assert settings.effective_supabase_secret_key == "sb_secret_mask_check_value"
    assert "sb_secret_mask_check_value" not in repr(settings)


def test_cors_origins_parses_comma_separated_and_json_formats() -> None:
    csv_settings = Settings(
        _env_file=None,
        cors_allowed_origins="https://dept.pravah.gov.in, https://dev.pravah.gov.in",
    )
    assert csv_settings.cors_allowed_origins == [
        "https://dept.pravah.gov.in",
        "https://dev.pravah.gov.in",
    ]

    json_settings = Settings(
        _env_file=None,
        cors_allowed_origins='["http://localhost:3000","http://127.0.0.1:5173"]',
    )
    assert json_settings.cors_allowed_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ]


def test_invalid_environment_and_log_level_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="invalid_env")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="VERBOSE")

    normalized = Settings(_env_file=None, log_level="debug")
    assert normalized.log_level == "DEBUG"


def test_invalid_prefixes_and_connection_urls_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="api/v1")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="/api/v1/")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///local.db")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_url="ftp://invalid.supabase.co")


def test_production_rejects_wildcard_cors_with_credentials() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            cors_allowed_origins=["*"],
            cors_allow_credentials=True,
        )


def test_secret_fields_are_masked_in_repr() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:topsecret@localhost:5432/pravah",
        supabase_anon_key="anon-secret-token",
        supabase_publishable_key="sb_publishable_masked_check",
        supabase_secret_key="sb_secret_masked_check",
        groq_api_key="gsk_primary_secret_masked",
        groq_api_keys="gsk_backup_one_masked,gsk_backup_two_masked",
    )
    rendered = repr(settings)
    assert "topsecret" not in rendered
    assert "anon-secret-token" not in rendered
    assert "sb_publishable_masked_check" not in rendered
    assert "sb_secret_masked_check" not in rendered
    assert "gsk_primary_secret_masked" not in rendered
    assert "gsk_backup_one_masked" not in rendered
    assert settings.effective_groq_api_keys == [
        "gsk_primary_secret_masked",
        "gsk_backup_one_masked",
        "gsk_backup_two_masked",
    ]
    assert settings.is_real_llm_configured is True
