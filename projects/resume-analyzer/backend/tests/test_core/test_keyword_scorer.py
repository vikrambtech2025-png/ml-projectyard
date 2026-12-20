from __future__ import annotations

import pytest

from app.config import Settings
from app.core.scoring.keyword_scorer import (
    compute_keyword_score,
    score_keywords,
)


@pytest.fixture
def settings() -> Settings:
    return Settings()


class TestScoreKeywords:
    def test_exact_match(self, settings: Settings) -> None:
        resume = "Python developer with FastAPI experience"
        jd = "Looking for Python and FastAPI developer"
        results = score_keywords(resume, jd, settings)

        matched_keywords = {k.keyword for k in results["matched"]}
        assert "python" in matched_keywords
        assert "fastapi" in matched_keywords or "python fastapi" in matched_keywords

    def test_missing_keywords(self, settings: Settings) -> None:
        resume = "Python developer"
        jd = "Looking for Kubernetes Docker and Terraform experience"
        results = score_keywords(resume, jd, settings)

        assert len(results["missing"]) > 0
        missing_keywords = {k.keyword for k in results["missing"]}
        assert "kubernetes" in missing_keywords or "docker" in missing_keywords

    def test_empty_jd(self, settings: Settings) -> None:
        results = score_keywords("Python developer", "", settings)
        assert len(results["matched"]) == 0
        assert len(results["missing"]) == 0

    def test_fuzzy_match(self, settings: Settings) -> None:
        resume = "Javascript developer with React.js"
        jd = "Looking for JavaScript and React experience"
        results = score_keywords(resume, jd, settings)

        # Should have at least some matched or weak keywords
        total = len(results["matched"]) + len(results["weak"])
        assert total > 0


class TestComputeKeywordScore:
    def test_all_matched(self) -> None:
        results = {
            "matched": [1, 2, 3],
            "missing": [],
            "weak": [],
        }
        assert compute_keyword_score(results) == 100

    def test_all_missing(self) -> None:
        results = {
            "matched": [],
            "missing": [1, 2, 3],
            "weak": [],
        }
        assert compute_keyword_score(results) == 0

    def test_half_matched_half_weak(self) -> None:
        results = {
            "matched": [1, 2],
            "missing": [],
            "weak": [3, 4],
        }
        score = compute_keyword_score(results)
        # (2 + 0.5*2) / 4 * 100 = 75
        assert score == 75

    def test_empty_results(self) -> None:
        results = {"matched": [], "missing": [], "weak": []}
        assert compute_keyword_score(results) == 0
