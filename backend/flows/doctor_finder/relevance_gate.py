"""Deterministic relevance gate: an author is listed for a disease only if one of their papers names it.

The FOP doctor search once ran on the FD gene (GNAS) because "dysplasia" matched inside "Fibrodysplasia", and listed pancreatic-cancer pathologists as FOP specialists; a migration later removed 954 of 2157 authors whose key papers never mention FOP or ACVR1. Fixing the resolver fixed that run, not the class. This gate runs inside the finder on every run: keep an author only when at least one paper title (or abstract, when stored) mentions the disease name, an alias, or the disease's gene as whole words, and keep only those papers as their key papers.
"""

from __future__ import annotations

import re
from typing import Any

# Single words too generic to stand for one disease on their own ("dysplasia" alone would admit every other dysplasia).
_GENERIC_TERMS = frozenset({"dysplasia", "syndrome", "disease", "disorder", "cancer", "tumor", "tumour", "carcinoma", "neoplasm", "bone", "rare"})
_MIN_TERM_CHARS = 3


def _norm(text: str) -> str:
    return " " + " ".join(re.split(r"[^a-z0-9]+", text.casefold())).strip() + " "


def topic_terms(disease_name: str, aliases: list[str], genes: list[str]) -> list[str]:
    """Normalised whole-word terms that name the disease: its name, aliases (not generic single words) and gene symbols."""
    terms: list[str] = []
    for raw in [disease_name, *aliases, *genes]:
        term = _norm(str(raw or "")).strip()
        if len(term) < _MIN_TERM_CHARS or term in _GENERIC_TERMS or term in terms:
            continue
        terms.append(term)
    return terms


def split_genes(raw: Any) -> list[str]:
    """'PTPN11, SOS1' or ['GNAS'] -> ['PTPN11', 'SOS1']."""
    items = raw if isinstance(raw, list) else re.split(r"[,;/\s]+", str(raw or ""))
    return [str(g).strip() for g in items if str(g).strip()]


def paper_mentions_topic(paper: dict[str, Any], terms: list[str]) -> bool:
    text = _norm(f"{paper.get('title') or ''} {paper.get('abstract') or ''}")
    return any(f" {t} " in text for t in terms)


def gate_authors(authors: list[dict[str, Any]], terms: list[str]) -> tuple[list[dict[str, Any]], int]:
    """(kept authors with only their on-topic papers, number of authors dropped). No terms means nothing can be checked: everyone is dropped rather than listed unchecked."""
    kept: list[dict[str, Any]] = []
    for author in authors:
        papers = [p for p in (author.get("papers") or []) if isinstance(p, dict) and paper_mentions_topic(p, terms)]
        if papers:
            kept.append({**author, "papers": papers})
    return kept, len(authors) - len(kept)
