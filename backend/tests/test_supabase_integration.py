"""External Supabase and PostgreSQL integration tests.

- Live Supabase Auth/JWKS checks run whenever SUPABASE_URL and a client key are set in .env.
- PostgreSQL/PostGIS and schema checks remain skipped until DATABASE_URL is configured.
"""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import check_database_health, get_engine


def _load_env_settings() -> Settings:
    return Settings()


def _has_live_supabase_auth_env() -> bool:
    cfg = _load_env_settings()
    has_key = bool(
        (cfg.supabase_anon_key and cfg.supabase_anon_key.get_secret_value().strip())
        or (cfg.supabase_publishable_key and cfg.supabase_publishable_key.get_secret_value().strip())
    )
    return bool(cfg.supabase_url and has_key)


def _has_live_database_env() -> bool:
    return _load_env_settings().is_database_configured


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_supabase_auth_env(),
    reason="Supabase URL and client key are not configured in environment/.env.",
)
def test_live_supabase_auth_and_jwks_reachable() -> None:
    cfg = _load_env_settings()
    assert cfg.supabase_url is not None
    client_key = (
        cfg.supabase_publishable_key.get_secret_value()
        if cfg.supabase_publishable_key
        else cfg.supabase_anon_key.get_secret_value()  # type: ignore[union-attr]
    )

    auth_resp = httpx.get(
        f"{cfg.supabase_url}/auth/v1/settings",
        headers={"apikey": client_key},
        timeout=10.0,
    )
    assert auth_resp.status_code == 200

    jwks_resp = httpx.get(
        f"{cfg.supabase_url}/auth/v1/.well-known/jwks.json",
        timeout=10.0,
    )
    assert jwks_resp.status_code == 200
    jwks_body = jwks_resp.json()
    assert isinstance(jwks_body.get("keys"), list)
    assert len(jwks_body["keys"]) >= 1


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_database_env(),
    reason="Pending database credential: PostgreSQL DATABASE_URL is not configured in backend/.env.",
)
def test_live_postgresql_connectivity_and_postgis_extension() -> None:
    settings = _load_env_settings()
    health = check_database_health(settings)
    assert health.configured is True
    assert health.reachable is True
    assert health.status == "healthy"

    engine = get_engine(settings)
    assert engine is not None
    with engine.connect() as conn:
        postgis_version = conn.execute(text("SELECT PostGIS_Version()")).scalar_one()
        assert postgis_version


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_database_env(),
    reason="Pending database credential: PostgreSQL DATABASE_URL is not configured in backend/.env.",
)
def test_live_supabase_schema_seed_departments_present() -> None:
    settings = _load_env_settings()
    engine = get_engine(settings)
    assert engine is not None
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM public.departments")).scalar_one()
        assert count >= 8
