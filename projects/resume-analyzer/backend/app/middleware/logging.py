from __future__ import annotations

import logging
import time
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("app.access")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Logs every request/response with structured context.

    Captures: method, path, status code, process time, client IP, user agent.
    Uses JSON-structured logging when python-json-logger is configured.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        request_id = getattr(request.state, "request_id", "")

        log_data: dict[str, Any] = {
            "method": request.method,
            "path": request.url.path,
            "query": str(request.query_params) if request.query_params else None,
            "client_ip": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent", ""),
            "request_id": request_id,
        }

        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - start) * 1000
            log_data["status"] = 500
            log_data["elapsed_ms"] = round(elapsed_ms, 2)
            logger.error("request_failed", extra=log_data)
            raise

        elapsed_ms = (time.perf_counter() - start) * 1000
        log_data["status"] = response.status_code
        log_data["elapsed_ms"] = round(elapsed_ms, 2)

        if response.status_code >= 500:
            logger.error("request_error", extra=log_data)
        elif response.status_code >= 400:
            logger.warning("request_client_error", extra=log_data)
        else:
            logger.info("request_completed", extra=log_data)

        response.headers["X-Process-Time"] = f"{elapsed_ms:.2f}ms"
        return response
