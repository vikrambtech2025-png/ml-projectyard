from __future__ import annotations

import logging
import re

from rapidfuzz import fuzz

from app.config import Settings
from app.models.schemas import KeywordResult

logger = logging.getLogger(__name__)

# Common verbs/prepositions that pollute bigrams
_BIGRAM_JUNK = {
    "looking", "using", "used", "work", "works", "working", "enjoys",
    "enjoy", "able", "must", "like", "also", "will", "can", "may",
    "should", "would", "could", "need", "needs", "want", "wants",
    "ensure", "help", "helping", "provide", "providing", "ability",
    "experience", "including", "including", "related", "relevant",
}


def _tokenize(text: str, stopwords: set[str]) -> list[str]:
    """Lowercase, strip punctuation, remove stopwords, return tokens."""
    tokens = re.findall(r"[a-zA-Z0-9+#.]+", text.lower())
    return [t for t in tokens if t not in stopwords and len(t) > 1]


def _extract_phrases(text: str, stopwords: set[str]) -> list[str]:
    """Extract meaningful single keywords and filtered bigrams from text.

    Bigrams are filtered to reduce noise:
    - Both tokens must be > 2 chars
    - First token must not be a common verb/preposition
    - At least one token should look like a technical term (contains digits, has 4+ chars, etc.)
    """
    tokens = _tokenize(text, stopwords)

    # Single keywords (dedup preserving order)
    singles = list(dict.fromkeys(tokens))

    # Filtered bigrams
    bigrams = []
    for i in range(len(tokens) - 1):
        t1, t2 = tokens[i], tokens[i + 1]
        if len(t1) <= 2 or len(t2) <= 2:
            continue
        if t1 in _BIGRAM_JUNK or t2 in _BIGRAM_JUNK:
            continue
        bigrams.append(f"{t1} {t2}")

    return singles + bigrams


def _extract_jd_keywords(jd_text: str, settings: Settings) -> list[str]:
    """Extract important keywords from the job description.

    Strategy: extract meaningful tokens and filtered bigrams, deduplicate,
    and return in order of appearance.
    """
    phrases = _extract_phrases(jd_text, settings.stopwords)
    seen = set()
    unique = []
    for p in phrases:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


def _build_resume_bigrams(resume_tokens: list[str]) -> list[str]:
    """Build filtered bigrams from resume tokens for phrase-level matching."""
    bigrams = []
    for i in range(len(resume_tokens) - 1):
        t1, t2 = resume_tokens[i], resume_tokens[i + 1]
        if len(t1) > 1 and len(t2) > 1:
            bigrams.append(f"{t1} {t2}")
    return bigrams


def _fuzzy_score(
    needle: str,
    haystack_tokens: list[str],
    haystack_bigrams: list[str],
    threshold: float,
) -> float:
    """Compute best fuzzy match score of needle against haystack.

    For single-word keywords: compare against individual tokens using ratio().
    For multi-word keywords: also compare against resume bigrams using token_set_ratio().
    Uses ratio() instead of partial_ratio() to avoid false positives from substring matches.
    """
    best_score = 0.0
    needle_words = needle.split()
    is_multiword = len(needle_words) > 1

    # For single-word keywords, compare against tokens
    if not is_multiword:
        for token in haystack_tokens:
            score = fuzz.ratio(needle, token) / 100.0
            if score > best_score:
                best_score = score
            if best_score >= 1.0:
                break
        # Also try partial for short words (e.g., "js" in "javascript")
        if best_score < 1.0 and len(needle) <= 3:
            for token in haystack_tokens:
                if needle in token and len(token) > len(needle):
                    score = len(needle) / len(token)
                    if score > best_score:
                        best_score = score
    else:
        # For multi-word keywords, compare against resume bigrams first (best match)
        for bigram in haystack_bigrams:
            score = fuzz.token_set_ratio(needle, bigram) / 100.0
            if score > best_score:
                best_score = score
            if best_score >= 1.0:
                break

        # Also check if ALL individual words exist in resume (exact multi-word match)
        if all(w in haystack_tokens for w in needle_words):
            best_score = 1.0

    return best_score if best_score >= threshold else 0.0


def score_keywords(
    resume_text: str,
    jd_text: str,
    settings: Settings,
) -> dict[str, list[KeywordResult]]:
    """Score resume against job description keywords.

    Returns dict with keys: 'matched', 'missing', 'weak'.
    Each keyword from JD is checked against resume using:
    1. Exact substring match (score = 1.0)
    2. All individual tokens present (score = 1.0)
    3. Fuzzy match (score = 0.0-1.0)
    4. No match (score = 0.0) → missing
    """
    jd_keywords = _extract_jd_keywords(jd_text, settings)
    resume_tokens = _tokenize(resume_text, settings.stopwords)
    resume_bigrams = _build_resume_bigrams(resume_tokens)
    resume_lower = resume_text.lower()

    matched: list[KeywordResult] = []
    missing: list[KeywordResult] = []
    weak: list[KeywordResult] = []

    for keyword in jd_keywords:
        # 1. Exact substring match in resume
        if keyword in resume_lower:
            matched.append(
                KeywordResult(keyword=keyword, matched=True, score=1.0, source="jd")
            )
            continue

        # 2. Exact token match — all individual words present
        keyword_tokens = keyword.split()
        if all(t in resume_tokens for t in keyword_tokens):
            matched.append(
                KeywordResult(keyword=keyword, matched=True, score=1.0, source="jd")
            )
            continue

        # 3. Fuzzy match (uses ratio() for singles, token_set_ratio() for phrases)
        # Use higher threshold for partial matches
        fuzzy = _fuzzy_score(keyword, resume_tokens, resume_bigrams, 0.85)
        if fuzzy >= 0.95:
            matched.append(
                KeywordResult(keyword=keyword, matched=True, score=fuzzy, source="jd")
            )
        elif fuzzy >= 0.65:
            weak.append(
                KeywordResult(keyword=keyword, matched=False, score=fuzzy, source="jd")
            )
        else:
            missing.append(
                KeywordResult(keyword=keyword, matched=False, score=0.0, source="jd")
            )

    return {"matched": matched, "missing": missing, "weak": weak}


def compute_keyword_score(results: dict[str, list[KeywordResult]]) -> int:
    """Compute keyword score (0-100) from scoring results.

    Formula: (matched_count + 0.5 * weak_count) / total_keywords * 100
    """
    total = len(results["matched"]) + len(results["missing"]) + len(results["weak"])
    if total == 0:
        return 0

    weighted = len(results["matched"]) + 0.5 * len(results["weak"])
    return min(100, int(round(weighted / total * 100)))
