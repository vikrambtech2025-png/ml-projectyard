from __future__ import annotations

from collections import Counter

from app.models.schemas import FormattingIssue

# Fonts commonly flagged as ATS-unfriendly
DECORATIVE_FONT_PATTERNS = [
    "wingding", "symbol", "zapf", "decorative", "script", "calligraph",
    "brush", "comic", "papyrus", "jokerman", "broadway", "playbill",
]

# Maximum deductions per category to prevent multi-page resumes from being unfairly penalized
MAX_ISSUES_PER_CATEGORY = 3


def compute_ats_score(issues: list[FormattingIssue]) -> int:
    """Compute ATS readability score (0-100) from formatting issues.

    Scoring formula:
    - Start at 100
    - Each 'error' severity issue deducts 8 points
    - Each 'warning' severity issue deducts 3 points
    - Capped at MAX_ISSUES_PER_CATEGORY per category to prevent unfair multi-page penalties
    - Minimum score is 0
    """
    # Count issues per category, capped
    category_counts: Counter[str] = Counter()
    capped_issues: list[FormattingIssue] = []

    for issue in issues:
        count = category_counts[issue.category]
        if count < MAX_ISSUES_PER_CATEGORY:
            capped_issues.append(issue)
            category_counts[issue.category] = count + 1

    score = 100
    for issue in capped_issues:
        if issue.severity == "error":
            score -= 8
        elif issue.severity == "warning":
            score -= 3
    return max(0, score)


def check_columns(x_positions: list[float], page_num: int) -> FormattingIssue | None:
    """Detect multi-column layout from word x-positions.

    Buckets x-positions into 40-point ranges. If more than 4 distinct
    columns are detected, flags as a potential multi-column layout.
    """
    if not x_positions:
        return None

    bucket_size = 40
    buckets = sorted(set(int(x / bucket_size) for x in x_positions))

    if len(buckets) > 4:
        return FormattingIssue(
            severity="warning",
            category="column",
            message=f"Possible multi-column layout detected ({len(buckets)} distinct text regions)",
            page=page_num,
        )
    return None


def check_text_block_count(block_count: int, page_num: int) -> FormattingIssue | None:
    """Flag complex layouts with excessive text blocks."""
    if block_count > 15:
        return FormattingIssue(
            severity="warning",
            category="layout",
            message=f"Complex layout with {block_count} text blocks — may confuse ATS parsers",
            page=page_num,
        )
    return None


def check_fonts(fonts: set[str]) -> FormattingIssue | None:
    """Detect decorative or unusual fonts."""
    unusual = set()
    for font in fonts:
        font_lower = font.lower()
        for pattern in DECORATIVE_FONT_PATTERNS:
            if pattern in font_lower:
                unusual.add(font)
                break

    if unusual:
        return FormattingIssue(
            severity="error",
            category="font",
            message=f"Unusual/decorative fonts detected: {', '.join(sorted(unusual))}",
        )
    return None
