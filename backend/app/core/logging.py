"""Structured logging setup and request correlation context."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from app.core.config import LogFormatType, LogLevelType

request_id_ctx_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_EXTRA_FIELDS = (
    "method",
    "path",
    "status_code",
    "duration_ms",
    "error_code",
)


def get_request_id() -> str | None:
    """Return the active correlation request ID if inside a request context."""
    return request_id_ctx_var.get()


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line UTC JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        req_id = getattr(record, "request_id", None) or get_request_id()
        if req_id:
            payload["request_id"] = req_id

        for field_name in _EXTRA_FIELDS:
            value = getattr(record, field_name, None)
            if value is not None:
                payload[field_name] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


class StructuredTextFormatter(logging.Formatter):
    """Human-readable log formatter including request correlation ID."""

    def format(self, record: logging.LogRecord) -> str:
        ts = (
            datetime.fromtimestamp(record.created, tz=timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        req_id = getattr(record, "request_id", None) or get_request_id() or "-"
        base = f"{ts} | {record.levelname:<8} | {record.name} | req={req_id} | {record.getMessage()}"
        if record.exc_info:
            return f"{base}\n{self.formatException(record.exc_info)}"
        return base


def configure_logging(log_level: LogLevelType = "INFO", log_format: LogFormatType = "json") -> None:
    """Configure root and application loggers consistently."""
    formatter: logging.Formatter = (
        StructuredJsonFormatter() if log_format == "json" else StructuredTextFormatter()
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level, logging.INFO))

    for noisy_logger in ("uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(noisy_logger)
        logger.handlers.clear()
        logger.propagate = True
