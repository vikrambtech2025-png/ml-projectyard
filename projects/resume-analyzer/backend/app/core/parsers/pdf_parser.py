from __future__ import annotations

import logging
from pathlib import Path

import pdfplumber

from app.core.ats.formatting import (
    check_columns,
    check_fonts,
    check_text_block_count,
)
from app.core.parsers.base import BaseParser, ParsedResume
from app.exceptions import ParseError
from app.models.schemas import FormattingIssue

logger = logging.getLogger(__name__)

# Font patterns that indicate ATS-unreadable text in PDF character data
WHITELIST_FONT_WEIGHTS = ["regular", "bold", "italic", "light", "medium", "black", "book"]


class PDFParser(BaseParser):
    """PDF resume parser using pdfplumber.

    Extracts text, detects tables/images/fonts, and identifies
    ATS formatting issues at both page and document level.
    """

    @property
    def supported_extensions(self) -> list[str]:
        return [".pdf"]

    def parse(self, file_path: Path) -> ParsedResume:
        try:
            return self._parse_inner(file_path)
        except ParseError:
            raise
        except Exception as e:
            raise ParseError(
                f"Failed to parse PDF: {e}",
                details={"file": str(file_path), "error_type": type(e).__name__},
            )

    def _parse_inner(self, file_path: Path) -> ParsedResume:
        all_text_parts: list[str] = []
        all_fonts: set[str] = set()
        all_issues: list[FormattingIssue] = []
        total_tables = 0
        total_images = 0
        has_white_text = False

        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)

                for page in pdf.pages:
                    page_num = page.page_number

                    # ── Extract text ──
                    page_text = page.extract_text() or ""
                    all_text_parts.append(page_text)

                    # ── Table detection ──
                    tables = page.find_tables()
                    if tables:
                        total_tables += len(tables)
                        all_issues.append(
                            FormattingIssue(
                                severity="error",
                                category="table",
                                message=f"{len(tables)} table(s) found — most ATS cannot parse tables",
                                page=page_num,
                            )
                        )

                    # ── Image detection ──
                    images = page.images or []
                    if images:
                        total_images += len(images)
                        all_issues.append(
                            FormattingIssue(
                                severity="warning",
                                category="image",
                                message=f"{len(images)} image(s) found — ATS will ignore image content",
                                page=page_num,
                            )
                        )

                    # ── Font analysis ──
                    page_fonts = set()
                    has_page_white = False
                    for char in page.chars:
                        fontname = char.get("fontname", "")
                        if fontname:
                            page_fonts.add(fontname)
                            # Check for white/invisible text
                            color = char.get("stroking_color") or char.get("non_stroking_color")
                            if color and isinstance(color, (list, tuple)):
                                if all(c > 0.99 for c in color if isinstance(c, (int, float))):
                                    has_page_white = True

                    all_fonts.update(page_fonts)

                    if has_page_white:
                        has_white_text = True
                        all_issues.append(
                            FormattingIssue(
                                severity="error",
                                category="white_text",
                                message="White/invisible text detected — possible keyword stuffing",
                                page=page_num,
                            )
                        )

                    # ── Column detection ──
                    words = page.extract_words() or []
                    x_positions = [w["x0"] for w in words if "x0" in w]
                    col_issue = check_columns(x_positions, page_num)
                    if col_issue:
                        all_issues.append(col_issue)

                    # ── Complex layout detection ──
                    text_blocks = page.objects.get("textboxhorizontal", [])
                    block_issue = check_text_block_count(len(text_blocks), page_num)
                    if block_issue:
                        all_issues.append(block_issue)

                # ── Document-level font check ──
                font_issue = check_fonts(all_fonts)
                if font_issue:
                    all_issues.append(font_issue)

        except Exception as e:
            if isinstance(e, ParseError):
                raise
            raise ParseError(f"pdfplumber error: {e}")

        combined_text = "\n\n".join(part for part in all_text_parts if part)

        return ParsedResume(
            text=combined_text,
            page_count=page_count,
            fonts_used=all_fonts,
            has_images=total_images > 0,
            has_tables=total_tables > 0,
            has_white_text=has_white_text,
            metadata={
                "total_tables": total_tables,
                "total_images": total_images,
                "unique_fonts": len(all_fonts),
            },
            formatting_issues=all_issues,
        )
