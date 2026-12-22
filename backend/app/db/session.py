"""Database engine lifecycle and unconfigured-safe health probe."""

from __future__ import annotations

import logging
from collections.abc import Generator
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger("pravah.db")


@dataclass(frozen=True)
class DatabaseHealthResult:
    status: Literal["unconfigured", "healthy", "unhealthy"]
    configured: bool
    reachable: bool
    message: str


@lru_cache(maxsize=4)
def _cached_engine(database_url: str, pool_size: int, max_overflow: int, connect_timeout: int) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        connect_args={"connect_timeout": connect_timeout},
    )


def get_engine(settings: Settings | None = None) -> Engine | None:
    """Return SQLAlchemy engine when DATABASE_URL is configured, else None."""
    cfg = settings or get_settings()
    if not cfg.is_database_configured or cfg.database_url is None:
        return None
    return _cached_engine(
        cfg.database_url.get_secret_value(),
        cfg.db_pool_size,
        cfg.db_max_overflow,
        cfg.db_connect_timeout_seconds,
    )


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session] | None:
    """Return SQLAlchemy sessionmaker when database is configured, else None."""
    engine = get_engine(settings)
    if engine is None:
        return None
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a DB session once connectivity is configured."""
    factory = get_session_factory()
    if factory is None:
        raise ServiceUnavailableError(
            "Database is unconfigured. Complete Supabase connectivity in Subphase 1.2."
        )
    session = factory()
    try:
        yield session
    finally:
        session.close()


def check_database_health(settings: Settings | None = None) -> DatabaseHealthResult:
    """Inspect database configuration and reachability without exposing sensitive info."""
    cfg = settings or get_settings()
    if not cfg.is_database_configured:
        return DatabaseHealthResult(
            status="unconfigured",
            configured=False,
            reachable=False,
            message="Database is unconfigured. Supabase PostgreSQL connectivity has not been configured yet.",
        )

    engine = get_engine(cfg)
    if engine is None:
        return DatabaseHealthResult(
            status="unconfigured",
            configured=False,
            reachable=False,
            message="Database is unconfigured.",
        )

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return DatabaseHealthResult(
            status="healthy",
            configured=True,
            reachable=True,
            message="Database connectivity verified.",
        )
    except SQLAlchemyError:
        logger.warning("Configured database health probe failed.")
        return DatabaseHealthResult(
            status="unhealthy",
            configured=True,
            reachable=False,
            message="Database is configured but currently unreachable.",
        )
