from __future__ import annotations

import io
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Create a test client with overridden settings."""
    test_settings = Settings(
        debug=True,
        max_upload_size_mb=5,
        openai_api_key=None,  # Disable LLM in tests
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def settings() -> Settings:
    """Return test settings."""
    return Settings(
        debug=True,
        max_upload_size_mb=5,
        openai_api_key=None,
    )


@pytest.fixture
def sample_jd() -> str:
    """Return a sample job description for testing."""
    return (
        "We are looking for a Senior Python Developer with experience in FastAPI, "
        "Docker, Kubernetes, PostgreSQL, and REST API design. The ideal candidate "
        "should have strong skills in Python, SQL, JavaScript, React, and CI/CD "
        "pipelines. Experience with cloud platforms like AWS or GCP is preferred. "
        "Must have excellent communication skills and be able to work in an agile team."
    )


@pytest.fixture
def minimal_pdf_bytes() -> bytes:
    """Create a minimal valid PDF in memory for testing."""
    # Minimal PDF with text content
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]
   /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>
endobj
4 0 obj
<< /Length 230 >>
stream
BT
/F1 12 Tf
50 700 Td
(John Smith - Software Engineer) Tj
0 -20 Td
(FExperience) Tj
0 -20 Td
(Python Developer with 5 years experience in FastAPI and Django) Tj
0 -20 Td
(SSkills) Tj
0 -20 Td
(Python JavaScript SQL Docker React AWS) Tj
0 -20 Td
(SEducation) Tj
0 -20 Td
(BS Computer Science MIT 2019) Tj
ET
endstream
endobj
5 0 obj
<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>
endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000266 00000 n
0000000548 00000 n
trailer
<< /Size 6 /Root 1 0 R >>
startxref
627
%%EOF"""
    return pdf_content


@pytest.fixture
def minimal_docx_bytes() -> bytes:
    """Create a minimal valid DOCX in memory for testing."""
    from docx import Document

    doc = Document()
    doc.add_heading("John Smith - Software Engineer", level=1)
    doc.add_heading("Experience", level=2)
    doc.add_paragraph("Python Developer with 5 years experience in FastAPI and Django")
    doc.add_heading("Skills", level=2)
    doc.add_paragraph("Python JavaScript SQL Docker React AWS")
    doc.add_heading("Education", level=2)
    doc.add_paragraph("BS Computer Science MIT 2019")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture
def make_pdf_file(minimal_pdf_bytes):
    """Factory fixture: create a named temporary file with PDF content."""
    import tempfile

    def _make(name: str = "test_resume.pdf") -> Path:
        tmp = Path(tempfile.gettempdir()) / name
        tmp.write_bytes(minimal_pdf_bytes)
        return tmp

    yield _make
    # Cleanup handled by temp dir


@pytest.fixture
def make_docx_file(minimal_docx_bytes):
    """Factory fixture: create a named temporary file with DOCX content."""
    import tempfile

    def _make(name: str = "test_resume.docx") -> Path:
        tmp = Path(tempfile.gettempdir()) / name
        tmp.write_bytes(minimal_docx_bytes)
        return tmp

    yield _make
