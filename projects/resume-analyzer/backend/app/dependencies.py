from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings


def get_request_id(request: Request) -> str:
    """Extract request ID from request state (set by RequestIDMiddleware)."""
    return getattr(request.state, "request_id", "unknown")


SettingsDep = Annotated[Settings, Depends(get_settings)]
RequestIDDep = Annotated[str, Depends(get_request_id)]
