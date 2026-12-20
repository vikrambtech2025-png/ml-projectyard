from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, UploadFile

from app.dependencies import RequestIDDep, SettingsDep
from app.models.schemas import AnalysisResponse
from app.services.analyzer_service import analyze_resume

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analyze", tags=["analysis"])


@router.post(
    "",
    response_model=AnalysisResponse,
    summary="Analyze resume against job description",
    description=(
        "Upload a resume (PDF or DOCX) and provide a job description to receive "
        "a comprehensive ATS-style analysis including keyword matching, section "
        "detection, formatting checks, and optional AI-powered suggestions."
    ),
    responses={
        413: {"description": "File too large"},
        415: {"description": "Unsupported file type or MIME mismatch"},
        422: {"description": "Validation error or parse failure"},
    },
)
async def analyze(
    resume: UploadFile = File(
        ...,
        description="Resume file (PDF or DOCX, max 10MB)",
        media_type="application/octet-stream",
    ),
    job_description: str = Form(
        ...,
        description="Job description text (10-50000 characters)",
        min_length=10,
        max_length=50000,
    ),
    settings: SettingsDep = None,
    request_id: RequestIDDep = None,
) -> AnalysisResponse:
    """Upload a resume and paste a job description for ATS-style analysis."""
    logger.info(
        "analysis_requested",
        extra={
            "request_id": request_id,
            "file_name": resume.filename,
            "jd_length": len(job_description),
        },
    )

    return await analyze_resume(
        file=resume,
        job_description=job_description,
        settings=settings,
        request_id=request_id,
    )
