from __future__ import annotations

import logging
import time

from fastapi import UploadFile

from app.config import Settings
from app.core.ats.formatting import compute_ats_score
from app.core.scoring.keyword_scorer import compute_keyword_score, score_keywords
from app.core.scoring.section_detector import compute_section_score, detect_sections
from app.models.schemas import AnalysisResponse
from app.services.llm_service import get_llm_suggestions
from app.services.parser_service import parse_resume

logger = logging.getLogger(__name__)

# Score weights for overall composite
WEIGHT_KEYWORD = 0.50
WEIGHT_SECTION = 0.25
WEIGHT_ATS = 0.25


async def analyze_resume(
    file: UploadFile,
    job_description: str,
    settings: Settings,
    request_id: str,
) -> AnalysisResponse:
    """Full analysis pipeline: parse → score → format check → LLM suggestions.

    Pipeline:
    1. Validate and parse resume (PDF/DOCX) → ParsedResume
    2. Score keywords (TF-IDF-like + fuzzy matching)
    3. Detect resume sections
    4. Evaluate ATS formatting issues
    5. Compute composite scores
    6. Optionally get LLM suggestions
    7. Return structured AnalysisResponse
    """
    start = time.perf_counter()

    # ── Step 1: Parse resume ──
    parsed = await parse_resume(file, settings)
    logger.info(
        "pipeline_parse_complete",
        extra={"request_id": request_id, "text_length": len(parsed.text)},
    )

    # ── Step 2: Score keywords ──
    keyword_results = score_keywords(parsed.text, job_description, settings)
    keyword_score = compute_keyword_score(keyword_results)
    logger.info(
        "pipeline_keyword_complete",
        extra={
            "request_id": request_id,
            "keyword_score": keyword_score,
            "matched": len(keyword_results["matched"]),
            "missing": len(keyword_results["missing"]),
            "weak": len(keyword_results["weak"]),
        },
    )

    # ── Step 3: Detect sections ──
    sections = detect_sections(parsed.text, settings)
    section_score = compute_section_score(sections, settings.expected_sections)
    logger.info(
        "pipeline_section_complete",
        extra={
            "request_id": request_id,
            "section_score": section_score,
            "found": sum(1 for s in sections if s.found),
        },
    )

    # ── Step 4: ATS formatting check ──
    ats_score = compute_ats_score(parsed.formatting_issues)
    logger.info(
        "pipeline_ats_complete",
        extra={
            "request_id": request_id,
            "ats_score": ats_score,
            "issues": len(parsed.formatting_issues),
        },
    )

    # ── Step 5: Composite score ──
    overall_score = min(100, int(
        keyword_score * WEIGHT_KEYWORD
        + section_score * WEIGHT_SECTION
        + ats_score * WEIGHT_ATS
    ))

    # ── Step 6: Build response (once) ──
    processing_time_ms = (time.perf_counter() - start) * 1000

    response = AnalysisResponse(
        request_id=request_id,
        overall_score=overall_score,
        keyword_score=keyword_score,
        section_score=section_score,
        ats_score=ats_score,
        matched_keywords=keyword_results["matched"],
        missing_keywords=keyword_results["missing"],
        weak_keywords=keyword_results["weak"],
        sections=sections,
        formatting_issues=parsed.formatting_issues,
        resume_text_length=len(parsed.text),
        resume_pages=parsed.page_count,
        processing_time_ms=round(processing_time_ms, 2),
    )

    # ── Step 7: LLM suggestions (optional, adds to existing response) ──
    llm_suggestions = await get_llm_suggestions(
        jd_text=job_description,
        resume_text=parsed.text,
        analysis=response,
        settings=settings,
    )

    if llm_suggestions is not None:
        response = response.model_copy(update={"llm_suggestions": llm_suggestions})

    logger.info(
        "pipeline_complete",
        extra={
            "request_id": request_id,
            "overall_score": overall_score,
            "processing_time_ms": round(processing_time_ms, 2),
        },
    )

    return response
