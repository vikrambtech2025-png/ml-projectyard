from __future__ import annotations

import pytest

from app.core.ats.formatting import (
    check_columns,
    check_fonts,
    check_text_block_count,
    compute_ats_score,
)
from app.models.schemas import FormattingIssue


class TestComputeAtsScore:
    def test_no_issues(self) -> None:
        assert compute_ats_score([]) == 100

    def test_single_warning(self) -> None:
        issues = [
            FormattingIssue(severity="warning", category="image", message="Image found"),
        ]
        assert compute_ats_score(issues) == 97  # 100 - 3

    def test_single_error(self) -> None:
        issues = [
            FormattingIssue(severity="error", category="table", message="Table found"),
        ]
        assert compute_ats_score(issues) == 92  # 100 - 8

    def test_multiple_issues(self) -> None:
        issues = [
            FormattingIssue(severity="error", category="table", message="Table"),
            FormattingIssue(severity="error", category="text_box", message="Text box"),
            FormattingIssue(severity="warning", category="image", message="Image"),
            FormattingIssue(severity="warning", category="font", message="Font"),
        ]
        # 100 - 8 - 8 - 3 - 3 = 78
        assert compute_ats_score(issues) == 78

    def test_score_minimum_zero(self) -> None:
        # Use diverse categories to bypass per-category cap (3 max each)
        categories = ["table", "image", "font", "column", "layout", "text_box", "white_text", "special_char"]
        issues = [
            FormattingIssue(severity="error", category=categories[i % len(categories)], message=f"Issue {i}")
            for i in range(20)
        ]
        assert compute_ats_score(issues) == 0

    def test_per_category_cap(self) -> None:
        # 10 errors in same category → only 3 counted (cap)
        issues = [
            FormattingIssue(severity="error", category="table", message=f"Issue {i}")
            for i in range(10)
        ]
        # 3 * -8 = -24, score = 76
        assert compute_ats_score(issues) == 76


class TestCheckColumns:
    def test_single_column(self) -> None:
        x_positions = [50, 55, 60, 65, 70, 75]
        assert check_columns(x_positions, 1) is None

    def test_multi_column(self) -> None:
        # Simulate 5 distinct columns
        x_positions = [50, 100, 250, 350, 500, 50, 100, 250, 350, 500]
        result = check_columns(x_positions, 1)
        assert result is not None
        assert result.severity == "warning"
        assert result.category == "column"

    def test_empty_positions(self) -> None:
        assert check_columns([], 1) is None


class TestCheckTextBlockCount:
    def test_normal_layout(self) -> None:
        assert check_text_block_count(5, 1) is None

    def test_complex_layout(self) -> None:
        result = check_text_block_count(20, 1)
        assert result is not None
        assert result.severity == "warning"
        assert result.category == "layout"


class TestCheckFonts:
    def test_normal_fonts(self) -> None:
        assert check_fonts({"Helvetica", "Arial", "Times New Roman"}) is None

    def test_decorative_font(self) -> None:
        result = check_fonts({"Wingdings", "Arial"})
        assert result is not None
        assert result.severity == "error"
        assert "Wingdings" in result.message

    def test_script_font(self) -> None:
        result = check_fonts({"Brush Script MT", "Calibri"})
        assert result is not None
        assert "Brush Script MT" in result.message
