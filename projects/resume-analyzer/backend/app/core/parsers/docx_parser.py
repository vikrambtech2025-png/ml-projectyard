from __future__ import annotations

import logging
from pathlib import Path

from docx import Document

from app.core.ats.formatting import check_fonts
from app.core.parsers.base import BaseParser, ParsedResume
from app.exceptions import ParseError
from app.models.schemas import FormattingIssue

logger = logging.getLogger(__name__)


def _is_white_or_light(rgb_str: str) -> bool:
    """Check if an RGB hex string represents white or near-invisible text.

    Handles 6-char RGB format from python-docx (e.g., 'FFFFFF', 'F0F0F0').
    """
    if len(rgb_str) != 6:
        return False
    try:
        r = int(rgb_str[0:2], 16)
        g = int(rgb_str[2:4], 16)
        b = int(rgb_str[4:6], 16)
        return r > 240 and g > 240 and b > 240
    except ValueError:
        return False


class DOCXParser(BaseParser):
    """DOCX resume parser using python-docx.

    Extracts text with heading structure, detects tables/images/fonts,
    and identifies ATS formatting issues.
    """

    @property
    def supported_extensions(self) -> list[str]:
        return [".docx"]

    def parse(self, file_path: Path) -> ParsedResume:
        try:
            return self._parse_inner(file_path)
        except ParseError:
            raise
        except Exception as e:
            raise ParseError(
                f"Failed to parse DOCX: {e}",
                details={"file": str(file_path), "error_type": type(e).__name__},
            )

    def _parse_inner(self, file_path: Path) -> ParsedResume:
        all_text_parts: list[str] = []
        all_fonts: set[str] = set()
        all_issues: list[FormattingIssue] = []
        has_white_text = False

        try:
            doc = Document(file_path)
        except Exception as e:
            raise ParseError(f"Cannot open DOCX file: {e}")

        # ── Table detection + text extraction ──
        if doc.tables:
            all_issues.append(
                FormattingIssue(
                    severity="error",
                    category="table",
                    message=f"{len(doc.tables)} table(s) found — most ATS cannot parse tables",
                )
            )
            # Extract text from table cells so keyword scoring sees it
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        cell_text = cell.text.strip()
                        if cell_text:
                            all_text_parts.append(cell_text)

        # ── Process paragraphs ──
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                all_text_parts.append(text)

            # Collect fonts and check for issues
            for run in para.runs:
                if run.font.name:
                    all_fonts.add(run.font.name)

                # White/invisible text detection (luminance-based)
                if run.font.color and run.font.color.rgb:
                    rgb_str = str(run.font.color.rgb)
                    if _is_white_or_light(rgb_str):
                        has_white_text = True

        # ── Headers and footers ──
        for section in doc.sections:
            for header_footer in [section.header, section.footer]:
                if header_footer is not None:
                    for para in header_footer.paragraphs:
                        text = para.text.strip()
                        if text:
                            all_text_parts.append(text)

        # ── White text issue ──
        if has_white_text:
            all_issues.append(
                FormattingIssue(
                    severity="error",
                    category="white_text",
                    message="White/invisible text detected — possible keyword stuffing",
                )
            )

        # ── Check for text boxes via XML inspection ──
        try:
            body = doc.element.body
            txbox_count = len(body.findall(
                ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent"
            ))
            if txbox_count > 0:
                all_issues.append(
                    FormattingIssue(
                        severity="error",
                        category="text_box",
                        message=f"{txbox_count} text box(es) found — ATS cannot read text box content",
                    )
                )
        except Exception as e:
            logger.debug("XML text box inspection skipped: %s", e)

        # ── Font check ──
        font_issue = check_fonts(all_fonts)
        if font_issue:
            all_issues.append(font_issue)

        # ── Document metadata ──
        core_props = doc.core_properties
        metadata = {
            "title": core_props.title or "",
            "author": core_props.author or "",
            "subject": core_props.subject or "",
            "paragraph_count": len(doc.paragraphs),
            "table_count": len(doc.tables),
            "unique_fonts": len(all_fonts),
        }

        combined_text = "\n\n".join(all_text_parts)

        return ParsedResume(
            text=combined_text,
            page_count=1,
            fonts_used=all_fonts,
            has_tables=len(doc.tables) > 0,
            has_white_text=has_white_text,
            metadata=metadata,
            formatting_issues=all_issues,
        )
