"""Standardized exception classes and FastAPI exception handlers."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_request_id
from app.schemas.common import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger("pravah.exceptions")


class AppException(Exception):
    """Base application exception mapped to a consistent JSON error response."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "APPLICATION_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or []


class NotFoundError(AppException):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(
            message,
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictError(AppException):
    def __init__(self, message: str = "Resource state conflict detected.") -> None:
        super().__init__(
            message,
            code="CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
        )


class UnauthorizedError(AppException):
    def __init__(self, message: str = "Authentication credentials are required.") -> None:
        super().__init__(
            message,
            code="UNAUTHORIZED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class ForbiddenError(AppException):
    def __init__(self, message: str = "Insufficient permissions for this action.") -> None:
        super().__init__(
            message,
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class ValidationFailedError(AppException):
    def __init__(
        self,
        message: str = "Request validation failed.",
        *,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(
            message,
            code="VALIDATION_ERROR",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details=details,
        )


class ServiceUnavailableError(AppException):
    def __init__(self, message: str = "Dependent service is currently unavailable.") -> None:
        super().__init__(
            message,
            code="SERVICE_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class RateLimitExceededError(AppException):
    def __init__(
        self,
        message: str = "Report submission rate limit exceeded; retry briefly without discarding locally saved report.",
    ) -> None:
        super().__init__(
            message,
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


def _build_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request: Request,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None) or get_request_id()
    body = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            details=details or [],
        ),
        request_id=req_id,
        timestamp=datetime.now(timezone.utc),
    )
    headers = {"X-Request-ID": req_id} if req_id else None
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized JSON error handlers to the FastAPI application."""

    @app.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or get_request_id()
        logger.warning(
            "Application exception: %s",
            exc.message,
            extra={
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": exc.status_code,
                "error_code": exc.code,
            },
        )
        return _build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            request=request,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or get_request_id()
        details: list[ErrorDetail] = []
        for err in exc.errors():
            loc_parts = [str(part) for part in err.get("loc", ())]
            details.append(
                ErrorDetail(
                    field=".".join(loc_parts) if loc_parts else None,
                    message=str(err.get("msg", "Invalid value")),
                    issue_type=str(err.get("type", "validation_error")),
                )
            )
        logger.info(
            "Request validation failed",
            extra={
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
                "error_code": "VALIDATION_ERROR",
            },
        )
        return _build_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            message="One or more request parameters failed validation.",
            request=request,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            429: "RATE_LIMITED",
        }
        code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = str(exc.detail) if exc.detail else "HTTP request error."
        return _build_error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request=request,
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or get_request_id()
        logger.exception(
            "Unhandled server exception",
            exc_info=exc,
            extra={
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "error_code": "INTERNAL_SERVER_ERROR",
            },
        )
        # Never leak stack traces, connection URLs, or internal exceptions to callers
        return _build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
            request=request,
        )
