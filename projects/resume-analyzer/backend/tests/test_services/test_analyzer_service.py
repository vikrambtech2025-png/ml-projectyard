from __future__ import annotations

import io

import pytest
from fastapi import UploadFile

from app.config import Settings
from app.services.analyzer_service import analyze_resume


@pytest.fixture
def settings() -> Settings:
    return Settings(max_upload_size_mb=5, openai_api_key=None)


@pytest.mark.asyncio
class TestAnalyzeResume:
    async def test_full_pipeline_docx(
        self, settings: Settings, minimal_docx_bytes: bytes, sample_jd: str
    ) -> None:
        file = UploadFile(filename="resume.docx", file=io.BytesIO(minimal_docx_bytes))
        result = await analyze_resume(file, sample_jd, settings, "test-req-001")

        assert result.request_id == "test-req-001"
        assert 0 <= result.overall_score <= 100
        assert 0 <= result.keyword_score <= 100
        assert 0 <= result.section_score <= 100
        assert 0 <= result.ats_score <= 100
        assert result.resume_text_length > 0
        assert result.processing_time_ms > 0
        assert result.llm_suggestions is None  # No API key in test

    async def test_full_pipeline_pdf(
        self, settings: Settings, minimal_pdf_bytes: bytes, sample_jd: str
    ) -> None:
        file = UploadFile(filename="resume.pdf", file=io.BytesIO(minimal_pdf_bytes))
        result = await analyze_resume(file, sample_jd, settings, "test-req-002")

        assert 0 <= result.overall_score <= 100
        assert result.resume_pages is not None
        assert result.resume_pages >= 1

    async def test_keyword_scoring_works(
        self, settings: Settings, minimal_docx_bytes: bytes, sample_jd: str
    ) -> None:
        file = UploadFile(filename="resume.docx", file=io.BytesIO(minimal_docx_bytes))
        result = await analyze_resume(file, sample_jd, settings, "test-req-003")

        # JD mentions Python, FastAPI, Docker, etc. — resume mentions Python
        total_keywords = (
            len(result.matched_keywords)
            + len(result.missing_keywords)
            + len(result.weak_keywords)
        )
        assert total_keywords > 0

    async def test_section_detection(
        self, settings: Settings, minimal_docx_bytes: bytes, sample_jd: str
    ) -> None:
        file = UploadFile(filename="resume.docx", file=io.BytesIO(minimal_docx_bytes))
        result = await analyze_resume(file, sample_jd, settings, "test-req-004")

        # Our minimal doc has Experience, Skills, Education
        section_names = {s.name for s in result.sections}
        assert "experience" in section_names
        assert "skills" in section_names
        assert "education" in section_names
