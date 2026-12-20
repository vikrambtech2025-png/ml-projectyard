from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    # Application
    app_name: str = "Resume Analyzer"
    app_version: str = "1.0.0"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # File upload
    max_upload_size_mb: int = 10
    allowed_extensions: set[str] = {".pdf", ".docx"}
    allowed_mime_types: set[str] = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }

    # LLM (optional)
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    # Scoring thresholds
    keyword_match_threshold: float = 0.80
    strong_score: int = 70
    weak_score: int = 40

    # Expected resume sections for scoring
    expected_sections: list[str] = ["experience", "education", "skills", "summary"]

    # Section heading patterns (case-insensitive regex)
    section_patterns: dict[str, list[str]] = {
        "experience": [
            r"(?:^|\n)\s*(?:professional\s+)?experience(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*work\s+experience(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*employment(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*career\s+history(?:\s*[:\-—\*]|$|\s)",
        ],
        "education": [
            r"(?:^|\n)\s*education(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*academic(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*qualification(?:\s*[:\-—\*]|$|\s)",
        ],
        "skills": [
            r"(?:^|\n)\s*(?:technical\s+)?skills?(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*competencies(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*proficiencies(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*technologies(?:\s*[:\-—\*]|$|\s)",
        ],
        "summary": [
            r"(?:^|\n)\s*summary(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*objective(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*profile(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*about\s+me(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*professional\s+summary(?:\s*[:\-—\*]|$|\s)",
        ],
        "certifications": [
            r"(?:^|\n)\s*certifications?(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*licenses?(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*credentials(?:\s*[:\-—\*]|$|\s)",
        ],
        "projects": [
            r"(?:^|\n)\s*projects?(?:\s*[:\-—\*]|$|\s)",
            r"(?:^|\n)\s*portfolio(?:\s*[:\-—\*]|$|\s)",
        ],
    }

    # Stopwords for keyword extraction
    stopwords: set[str] = {
        "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
        "being", "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "can", "shall", "this", "that",
        "these", "those", "i", "we", "you", "he", "she", "it", "they", "me",
        "him", "her", "us", "them", "my", "your", "his", "its", "our", "their",
        "what", "which", "who", "whom", "where", "when", "why", "how", "all",
        "each", "every", "both", "few", "more", "most", "other", "some", "such",
        "no", "nor", "not", "only", "own", "same", "so", "than", "too", "very",
        "just", "because", "as", "until", "while", "about", "between", "through",
        "during", "before", "after", "above", "below", "up", "down", "out",
        "off", "over", "under", "again", "further", "then", "once", "here",
        "there", "if", "any", "also", "able", "using", "used", "use", "per",
        "via", "etc", "eg", "ie",
    }

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache
def get_settings() -> Settings:
    """Cached settings dependency — reads from .env once per process."""
    return Settings()
