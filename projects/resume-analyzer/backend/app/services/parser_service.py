from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

from fastapi import UploadFile

from app.config import Settings
from app.core.parsers.base import ParsedResume
from app.core.parsers.factory import get_parser
from app.exceptions import (
    FileMimeTypeError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)

logger = logging.getLogger(__name__)

# Magic bytes for file type verification
PDF_MAGIC = b"%PDF"
DOCX_MAGIC = b"PK"  # DOCX is a ZIP file, starts with PK


def _get_file_extension(filename: str | None) -> str:
    """Extract lowercase file extension from filename."""
    if not filename:
        return ""
    return Path(filename).suffix.lower()


def _get_file_size_mb(size_bytes: int) -> float:
    """Convert bytes to megabytes."""
    return size_bytes / (1024 * 1024)


async def validate_upload(file: UploadFile, settings: Settings) -> bytes:
    """Validate uploaded file: extension, size, MIME type via magic bytes.

    Returns the file contents as bytes.
    Raises FileTooLargeError, UnsupportedFileTypeError, or FileMimeTypeError on failure.
    """
    # 1. Check extension
    ext = _get_file_extension(file.filename)
    if ext not in settings.allowed_extensions:
        raise UnsupportedFileTypeError(file.filename or "unknown", settings.allowed_extensions)

    # 2. Read contents
    contents = await file.read()
    await file.seek(0)

    # 3. Check file size
    size_mb = _get_file_size_mb(len(contents))
    if size_mb > settings.max_upload_size_mb:
        raise FileTooLargeError(settings.max_upload_size_mb, size_mb)

    # 4. Verify magic bytes
    header = contents[:8]
    if ext == ".pdf" and not header.startswith(PDF_MAGIC):
        raise FileMimeTypeError(file.filename or "unknown", "application/octet-stream", settings.allowed_mime_types)
    if ext == ".docx" and not header.startswith(DOCX_MAGIC):
        raise FileMimeTypeError(file.filename or "unknown", "application/zip", settings.allowed_mime_types)

    logger.info(
        "file_validated",
        extra={
            "file_name": file.filename,
            "extension": ext,
            "size_mb": round(size_mb, 2),
        },
    )

    return contents


async def parse_resume(
    file: UploadFile,
    settings: Settings,
) -> ParsedResume:
    """Validate and parse a resume file.

    1. Validates the upload (extension, size, magic bytes)
    2. Saves to a temporary file for parser access
    3. Dispatches to the appropriate parser (PDF or DOCX)
    4. Returns unified ParsedResume with text, metadata, and formatting issues
    """
    contents = await validate_upload(file, settings)
    ext = _get_file_extension(file.filename)

    # Save to temporary file (parsers need file paths)
    suffix = ext
    tmp_path = Path(tempfile.mktemp(suffix=suffix))
    try:
        tmp_path.write_bytes(contents)
        parser = get_parser(ext)
        result = await asyncio.to_thread(parser.parse, tmp_path)
        logger.info(
            "resume_parsed",
            extra={
                "file_name": file.filename,
                "text_length": len(result.text),
                "page_count": result.page_count,
                "issues_count": len(result.formatting_issues),
            },
        )
        return result
    finally:
        tmp_path.unlink(missing_ok=True)
