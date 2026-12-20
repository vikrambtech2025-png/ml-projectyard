from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application error with HTTP status code and structured details."""

    def __init__(
        self,
        code: int = 500,
        message: str = "Internal server error",
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "type": type(self).__name__,
                "message": self.message,
                "details": self.details,
            }
        }


class FileTooLargeError(AppError):
    def __init__(self, max_size_mb: int, actual_size_mb: float) -> None:
        super().__init__(
            code=413,
            message=f"File too large: {actual_size_mb:.1f}MB exceeds maximum of {max_size_mb}MB",
            details={"max_size_mb": max_size_mb, "actual_size_mb": round(actual_size_mb, 1)},
        )


class UnsupportedFileTypeError(AppError):
    def __init__(self, filename: str, allowed: set[str]) -> None:
        super().__init__(
            code=415,
            message=f"Unsupported file type: '{filename}'. Allowed: {', '.join(sorted(allowed))}",
            details={"filename": filename, "allowed_extensions": sorted(allowed)},
        )


class FileMimeTypeError(AppError):
    def __init__(self, filename: str, detected_mime: str, allowed: set[str]) -> None:
        super().__init__(
            code=415,
            message=f"File MIME type mismatch: detected '{detected_mime}' for '{filename}'",
            details={
                "filename": filename,
                "detected_mime": detected_mime,
                "allowed_mimes": sorted(allowed),
            },
        )


class ParseError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code=422, message=message, details=details)


class AnalysisError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code=500, message=message, details=details)


class LLMServiceError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code=502, message=message, details=details)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers for consistent error responses."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.code, content=exc.to_dict())

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.status_code,
                    "type": "HTTPException",
                    "message": str(exc.detail),
                    "details": {},
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": 422,
                    "type": "ValidationError",
                    "message": "Request validation failed",
                    "details": {"fields": exc.errors()},
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception", extra={"path": request.url.path})
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": 500,
                    "type": "InternalServerError",
                    "message": "An unexpected error occurred" if not app.debug else str(exc),
                    "details": {},
                }
            },
        )
