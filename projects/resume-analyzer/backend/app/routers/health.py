from __future__ import annotations

from fastapi import APIRouter

from app.dependencies import SettingsDep
from app.models.schemas import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
async def health_check(settings: SettingsDep) -> HealthResponse:
    """Service health check — returns status, version, and LLM availability."""
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        llm_available=bool(settings.openai_api_key),
    )
