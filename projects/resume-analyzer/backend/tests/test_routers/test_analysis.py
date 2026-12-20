from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoint:
    def test_health_returns_ok(self, client: TestClient) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "llm_available" in data

    def test_health_llm_unavailable(self, client: TestClient) -> None:
        response = client.get("/api/v1/health")
        data = response.json()
        assert data["llm_available"] is False


class TestAnalyzeEndpoint:
    def test_analyze_with_docx(
        self, client: TestClient, minimal_docx_bytes: bytes, sample_jd: str
    ) -> None:
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.docx", io.BytesIO(minimal_docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"job_description": sample_jd},
        )
        assert response.status_code == 200
        data = response.json()
        assert "overall_score" in data
        assert "keyword_score" in data
        assert "section_score" in data
        assert "ats_score" in data
        assert "matched_keywords" in data
        assert "missing_keywords" in data
        assert "formatting_issues" in data
        assert "processing_time_ms" in data
        assert isinstance(data["overall_score"], int)
        assert 0 <= data["overall_score"] <= 100

    def test_analyze_with_pdf(
        self, client: TestClient, minimal_pdf_bytes: bytes, sample_jd: str
    ) -> None:
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.pdf", io.BytesIO(minimal_pdf_bytes), "application/pdf")},
            data={"job_description": sample_jd},
        )
        assert response.status_code == 200
        data = response.json()
        assert "overall_score" in data
        assert data["resume_pages"] is not None

    def test_analyze_rejects_invalid_extension(self, client: TestClient, sample_jd: str) -> None:
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
            data={"job_description": sample_jd},
        )
        assert response.status_code == 415

    def test_analyze_rejects_oversized_file(self, client: TestClient, sample_jd: str) -> None:
        # Create a file larger than 5MB (test setting)
        large_content = b"%PDF-1.4\n" + b"\x00" * (6 * 1024 * 1024)
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.pdf", io.BytesIO(large_content), "application/pdf")},
            data={"job_description": sample_jd},
        )
        assert response.status_code == 413

    def test_analyze_rejects_short_jd(
        self, client: TestClient, minimal_docx_bytes: bytes
    ) -> None:
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.docx", io.BytesIO(minimal_docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"job_description": "short"},
        )
        assert response.status_code == 422

    def test_analyze_returns_request_id(
        self, client: TestClient, minimal_docx_bytes: bytes, sample_jd: str
    ) -> None:
        response = client.post(
            "/api/v1/analyze",
            files={"resume": ("resume.docx", io.BytesIO(minimal_docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"job_description": sample_jd},
            headers={"X-Request-ID": "test-req-123"},
        )
        assert response.status_code == 200
        assert response.headers.get("X-Request-ID") == "test-req-123"
        data = response.json()
        assert data["request_id"] == "test-req-123"
