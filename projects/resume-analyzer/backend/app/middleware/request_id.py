from __future__ import annotations

import re
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

MAX_REQUEST_ID_LENGTH = 128
_REQUEST_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\.]+$")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Propagates X-Request-ID through request lifecycle.

    - Validates client-provided X-Request-ID (max 128 chars, alphanumeric + dash/dot/underscore)
    - Falls back to UUID4 generation for invalid or missing headers
    - Sets the ID on request.state for downstream access
    - Adds it to response headers for client-side tracing
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_id = request.headers.get("x-request-id", "")
        if (
            not raw_id
            or len(raw_id) > MAX_REQUEST_ID_LENGTH
            or not _REQUEST_ID_PATTERN.match(raw_id)
        ):
            req_id = uuid.uuid4().hex
        else:
            req_id = raw_id

        request.state.request_id = req_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response
