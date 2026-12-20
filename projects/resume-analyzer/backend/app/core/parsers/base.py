from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from app.models.schemas import FormattingIssue


@dataclass
class ParsedResume:
    """Unified output from any parser — text content + metadata + formatting issues."""

    text: str
    page_count: int = 1
    fonts_used: set[str] = field(default_factory=set)
    has_images: bool = False
    has_tables: bool = False
    has_text_boxes: bool = False
    has_white_text: bool = False
    has_special_chars: bool = False
    has_multi_column: bool = False
    metadata: dict = field(default_factory=dict)
    formatting_issues: list[FormattingIssue] = field(default_factory=list)


class BaseParser(ABC):
    """Abstract parser interface — all file parsers must implement these methods."""

    @abstractmethod
    def parse(self, file_path: Path) -> ParsedResume:
        """Parse the file and return structured resume data with formatting issues."""
        ...

    @property
    @abstractmethod
    def supported_extensions(self) -> list[str]:
        """Return list of supported file extensions (e.g., [".pdf"])."""
        ...
