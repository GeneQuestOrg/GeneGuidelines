from __future__ import annotations

import re

_NEGATION_RE = re.compile(
    r"(?:^|[\s(,;:])(?:(?:no|not|without|lack(?:s|ing|ed)?|absence\s+of|never|neither|nor)\s+(?:\w+\s+){0,2}|non-?)$"
)

_HIGH_PATTERNS = tuple(
    re.compile(rf"\b{p}\b")
    for p in (
        r"meta-analysis",
        r"systematic review",
        r"cochrane",
        r"randomized controlled",
        r"randomised controlled",
        r"randomized trial",
        r"randomised trial",
        r"rct",
        r"clinical trial",
        r"double-blind",
        r"double blind",
        r"practice guideline",
        r"guideline",
    )
)

_MID_PATTERNS = tuple(
    re.compile(rf"\b{p}\b")
    for p in (
        r"cohort",
        r"observational",
        r"case-control",
        r"case control",
        r"retrospective",
        r"prospective study",
        r"registry",
    )
)

_LOW_PATTERNS = tuple(
    re.compile(rf"\b{p}\b")
    for p in (
        r"case report",
        r"letter",
        r"editorial",
        r"comment",
    )
)


def _has_affirmative_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    for pat in patterns:
        for match in pat.finditer(text):
            prefix = text[max(0, match.start() - 40) : match.start()]
            # Split on sentence boundaries so negation in a previous sentence does not carry over.
            clause_prefix = re.split(r"[.!?\n]", prefix)[-1]
            if not _NEGATION_RE.search(clause_prefix):
                return True
    return False


def tier_from_text(text: str) -> str:
    """Classify evidence tier from article title and abstract text."""
    t = (text or "").lower()
    if _has_affirmative_match(t, _HIGH_PATTERNS):
        return "high"
    if _has_affirmative_match(t, _MID_PATTERNS):
        return "mid"
    for pat in _LOW_PATTERNS:
        if pat.search(t):
            return "low"
    return "other"
