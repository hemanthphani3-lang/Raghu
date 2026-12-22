"""Official Supabase Python SDK client helpers (server-only and user-JWT-scoped)."""

from __future__ import annotations

import httpx
from supabase import Client, ClientOptions, create_client

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError


def _default_httpx_client() -> httpx.Client:
    return httpx.Client(
        timeout=45.0,
        limits=httpx.Limits(max_keepalive_connections=0),
        transport=httpx.HTTPTransport(retries=3),
    )


def create_supabase_admin_client(settings: Settings) -> Client:
    """Create a privileged server-side Supabase client (never expose to frontends)."""
    secret_key = settings.effective_supabase_secret_key
    if not settings.supabase_url or not secret_key:
        raise ServiceUnavailableError("Server-side Supabase secret key is not configured.")
    options = ClientOptions(
        auto_refresh_token=False,
        persist_session=False,
        httpx_client=_default_httpx_client(),
    )
    return create_client(settings.supabase_url, secret_key, options=options)


def create_supabase_user_client(settings: Settings, access_token: str) -> Client:
    """Create a user-scoped Supabase client enforcing Row Level Security via user JWT."""
    client_key = settings.effective_supabase_client_key
    if not settings.supabase_url or not client_key:
        raise ServiceUnavailableError("Supabase client URL or publishable key is not configured.")
    options = ClientOptions(
        headers={"Authorization": f"Bearer {access_token}"},
        auto_refresh_token=False,
        persist_session=False,
        httpx_client=_default_httpx_client(),
    )
    return create_client(settings.supabase_url, client_key, options=options)
