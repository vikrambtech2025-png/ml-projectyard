from __future__ import annotations

import re

from app.config import Settings
from app.models.schemas import SectionStatus


def detect_sections(resume_text: str, settings: Settings) -> list[SectionStatus]:
    """Detect presence of expected resume sections using regex patterns.

    Checks the resume text against configured section heading patterns.
    Returns a SectionStatus for each section in settings.expected_sections
    plus any bonus sections found.
    """
    results: list[SectionStatus] = []
    found_sections: set[str] = set()

    for section_name in settings.expected_sections:
        patterns = settings.section_patterns.get(section_name, [])
        found = False
        page = None  # PDF page detection not available at text level

        for pattern in patterns:
            if re.search(pattern, resume_text, re.IGNORECASE | re.MULTILINE):
                found = True
                found_sections.add(section_name)
                break

        results.append(SectionStatus(name=section_name, found=found, page=page))

    # Check for bonus sections not in expected list
    for section_name, patterns in settings.section_patterns.items():
        if section_name not in found_sections:
            for pattern in patterns:
                if re.search(pattern, resume_text, re.IGNORECASE | re.MULTILINE):
                    results.append(SectionStatus(name=section_name, found=True, page=None))
                    break

    return results


def compute_section_score(sections: list[SectionStatus], expected: list[str]) -> int:
    """Compute section score (0-100) based on expected sections found.

    Only scores against the expected sections list.
    Bonus sections don't affect the score but are reported.
    """
    expected_sections = [s for s in sections if s.name in expected]
    if not expected_sections:
        return 0

    found_count = sum(1 for s in expected_sections if s.found)
    return min(100, int(round(found_count / len(expected_sections) * 100)))
