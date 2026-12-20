from __future__ import annotations

import pytest

from app.config import Settings
from app.core.scoring.section_detector import compute_section_score, detect_sections


@pytest.fixture
def settings() -> Settings:
    return Settings()


class TestDetectSections:
    def test_finds_experience(self, settings: Settings) -> None:
        text = "EXPERIENCE\nSoftware Engineer at Google\nBuilt stuff"
        sections = detect_sections(text, settings)
        names = {s.name: s.found for s in sections}
        assert names.get("experience") is True

    def test_finds_education(self, settings: Settings) -> None:
        text = "EDUCATION\nBS Computer Science MIT 2020"
        sections = detect_sections(text, settings)
        names = {s.name: s.found for s in sections}
        assert names.get("education") is True

    def test_finds_skills(self, settings: Settings) -> None:
        text = "TECHNICAL SKILLS\nPython, JavaScript, SQL, Docker"
        sections = detect_sections(text, settings)
        names = {s.name: s.found for s in sections}
        assert names.get("skills") is True

    def test_finds_summary(self, settings: Settings) -> None:
        text = "PROFESSIONAL SUMMARY\nExperienced developer with 10 years"
        sections = detect_sections(text, settings)
        names = {s.name: s.found for s in sections}
        assert names.get("summary") is True

    def test_missing_sections(self, settings: Settings) -> None:
        text = "Just some random text with no sections"
        sections = detect_sections(text, settings)
        # At least some expected sections should be missing
        missing = [s for s in sections if not s.found]
        assert len(missing) > 0

    def test_all_expected_sections_present(self, settings: Settings) -> None:
        text = """
        SUMMARY
        Software engineer

        EXPERIENCE
        Senior Dev at Company

        SKILLS
        Python Java SQL

        EDUCATION
        BS CS Stanford
        """
        sections = detect_sections(text, settings)
        expected = settings.expected_sections
        found_expected = [s for s in sections if s.name in expected and s.found]
        assert len(found_expected) == len(expected)


class TestComputeSectionScore:
    def test_all_found(self) -> None:
        from app.models.schemas import SectionStatus

        sections = [
            SectionStatus(name="experience", found=True),
            SectionStatus(name="education", found=True),
            SectionStatus(name="skills", found=True),
            SectionStatus(name="summary", found=True),
        ]
        assert compute_section_score(sections, ["experience", "education", "skills", "summary"]) == 100

    def test_half_found(self) -> None:
        from app.models.schemas import SectionStatus

        sections = [
            SectionStatus(name="experience", found=True),
            SectionStatus(name="education", found=True),
            SectionStatus(name="skills", found=False),
            SectionStatus(name="summary", found=False),
        ]
        assert compute_section_score(sections, ["experience", "education", "skills", "summary"]) == 50

    def test_none_found(self) -> None:
        from app.models.schemas import SectionStatus

        sections = [
            SectionStatus(name="experience", found=False),
            SectionStatus(name="education", found=False),
        ]
        assert compute_section_score(sections, ["experience", "education"]) == 0
