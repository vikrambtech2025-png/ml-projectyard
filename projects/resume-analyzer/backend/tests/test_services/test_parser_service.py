from __future__ import annotations

import io

import pytest
from fastapi import UploadFile

from app.config import Settings
from app.exceptions import FileTooLargeError, UnsupportedFileTypeError
from app.services.parser_service import validate_upload, parse_resume


@pytest.fixture
def settings() -> Settings:
    return Settings(max_upload_size_mb=5, openai_api_key=None)


@pytest.mark.asyncio
class TestValidateUpload:
    async def test_valid_pdf(self, settings: Settings) -> None:
        content = b"%PDF-1.4 fake content"
        file = UploadFile(filename="test.pdf", file=io.BytesIO(content))
        result = await validate_upload(file, settings)
        assert result == content

    async def test_valid_docx(self, settings: Settings) -> None:
        content = b"PK\x03\x04 fake docx"
        file = UploadFile(filename="test.docx", file=io.BytesIO(content))
        result = await validate_upload(file, settings)
        assert result == content

    async def test_rejects_exe(self, settings: Settings) -> None:
        file = UploadFile(filename="malware.exe", file=io.BytesIO(b"MZ\x90\x00"))
        with pytest.raises(UnsupportedFileTypeError):
            await validate_upload(file, settings)

    async def test_rejects_oversized(self, settings: Settings) -> None:
        content = b"%PDF-1.4" + b"\x00" * (6 * 1024 * 1024)
        file = UploadFile(filename="huge.pdf", file=io.BytesIO(content))
        with pytest.raises(FileTooLargeError):
            await validate_upload(file, settings)

    async def test_rejects_pdf_with_docx_magic(self, settings: Settings) -> None:
        from app.exceptions import FileMimeTypeError
        content = b"PK\x03\x04 this is not a pdf"
        file = UploadFile(filename="fake.pdf", file=io.BytesIO(content))
        with pytest.raises(FileMimeTypeError):
            await validate_upload(file, settings)


@pytest.mark.asyncio
class TestParseResume:
    async def test_parse_docx(self, settings: Settings, minimal_docx_bytes: bytes) -> None:
        file = UploadFile(
            filename="resume.docx",
            file=io.BytesIO(minimal_docx_bytes),
        )
        result = await parse_resume(file, settings)
        assert len(result.text) > 0
        assert "Python" in result.text
        assert result.page_count == 1

    async def test_parse_pdf(self, settings: Settings, minimal_pdf_bytes: bytes) -> None:
        file = UploadFile(
            filename="resume.pdf",
            file=io.BytesIO(minimal_pdf_bytes),
        )
        result = await parse_resume(file, settings)
        assert len(result.text) > 0
        assert result.page_count >= 1
