from __future__ import annotations

from app.core.parsers.base import BaseParser
from app.core.parsers.docx_parser import DOCXParser
from app.core.parsers.pdf_parser import PDFParser
from app.exceptions import UnsupportedFileTypeError

_PARSERS: dict[str, type[BaseParser]] = {
    ".pdf": PDFParser,
    ".docx": DOCXParser,
}


def get_parser(file_extension: str) -> BaseParser:
    """Factory: return the appropriate parser for the given file extension.

    Raises UnsupportedFileTypeError if no parser is registered for the extension.
    """
    ext = file_extension.lower()
    parser_cls = _PARSERS.get(ext)
    if parser_cls is None:
        raise UnsupportedFileTypeError(
            filename=f"file{ext}",
            allowed=set(_PARSERS.keys()),
        )
    return parser_cls()


def supported_extensions() -> list[str]:
    """Return all registered file extensions."""
    return sorted(_PARSERS.keys())
