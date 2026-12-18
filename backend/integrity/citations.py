"""Every PMID the product shows must be the paper it claims to be.

Why this exists: the first seed carried random fake PMIDs; a later "fix" swapped each for a real PMID "in the same clinical territory" but kept the invented titles, years, journals and author positions. A real PMID made the invention pass every existence check. A label such as "Boyce et al. 2019" for a paper whose first author is Javaid did the same in prose.

So the check is against what PubMed says, from a committed cache (``backend/data/pubmed_cache.json``, written by ``python3 -m backend.scripts.refresh_pubmed_cache``), and it compares the claim next to the PMID, not just the PMID: title, year, journal, author order, a doctor's author position, and any adjacent "Surname et al. YEAR" label. Stdlib only, no network: CI runs it in pytest and ``scripts/audit_live.py`` reuses it.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
CACHE_PATH = REPO / "backend" / "data" / "pubmed_cache.json"

# Product content: what a visitor can read, in the app, the API seeds and the public repo pages.
_CONTENT_GLOBS = (
    "backend/content_*.json",
    "backend/seed_data.json",
    "backend/seed_guidelines.json",
    "backend/guidelines/points/*.json",
    "frontend-public/src/**/*.ts",
    "frontend-public/src/**/*.tsx",
    "frontend-public/src/**/*.json",
    "packages/*/src/**/*.ts",
    "packages/*/src/**/*.tsx",
    "packages/*/src/**/*.json",
    "README.md",
    "VISION.md",
)
# Tests cite made-up PMIDs on purpose; build output and dependencies are not ours.
_EXCLUDED = re.compile(r"(\.test\.|\.spec\.|/__tests__/|/tests?/|/node_modules/|/dist/)")

TITLE_OVERLAP_MIN = 0.6
LABEL_WINDOW_CHARS = 200

_PMID_RE = re.compile(r"(?i)\bpmid\b[\"']?\s*[:=#]?\s*[\"']?(\d{4,9})\b|pubmed\.ncbi\.nlm\.nih\.gov/(\d{4,9})")
_PMID_LIST_RE = re.compile(r"(?i)\b(?:pmids|citations)\b[\"']?\s*[:=]\s*\[([^\]]*)\]")
_FIELD_RE = re.compile(
    r"""["']?\b(pmid|title|year|journal|authors|name|position)\b["']?\s*:\s*("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\d{1,9}\b|\[[^\]]*\])"""
)
# "Javaid et al. 2019", "Javaid MK et al., 2019", "Berg et al., *Surgery* 2025", "Nguengang Wakap et al., Eur J Hum Genet 2020".
_LABEL_RE = re.compile(
    r"\b((?:[A-Z][\w'’-]+\s+)?[A-Z][\w'’-]+)(?:\s+[A-Z]{1,3})?\s+et\s+al\.?,?\s+(?:\*?[A-Z][\w .&]{0,40}?\*?,?\s+)?\(?((?:19|20)\d{2})\b"
)
_STOPWORDS = frozenset("a an and as at by for from in its of on or the to with".split())
_NAME_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv"})
_HONORIFICS = re.compile(r"^(?:(?:prof|professor|dr|doctor|hab|md|phd|mgr)\.?\s+)+", re.I)


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


# ---------------------------------------------------------------------------
# Cache and files


def load_cache(path: Path = CACHE_PATH) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def content_files(repo: Path = REPO) -> list[Path]:
    found: set[Path] = set()
    for pattern in _CONTENT_GLOBS:
        for path in repo.glob(pattern):
            rel = "/" + path.relative_to(repo).as_posix()
            if path.is_file() and not _EXCLUDED.search(rel):
                found.add(path)
    return sorted(found)


# ---------------------------------------------------------------------------
# Normalisation


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", _fold(text)) if t and t not in _STOPWORDS}


def title_overlap(claimed: str, actual: str) -> float:
    """Share of the claimed title's words that PubMed's title also has (1.0 = all of them)."""
    claimed_tokens = _tokens(claimed)
    if not claimed_tokens:
        return 1.0
    return len(claimed_tokens & _tokens(actual)) / len(claimed_tokens)


def _journal_key(text: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", text).split(" : ")[0]
    return " ".join(re.split(r"[^a-z0-9]+", _fold(text))).strip()


def journal_matches(claimed: str, entry: dict[str, Any]) -> bool:
    key = _journal_key(claimed)
    return bool(key) and key in {_journal_key(str(entry.get("journal") or "")), _journal_key(str(entry.get("journalFull") or ""))}


def author_surname(name: str) -> str:
    """'Appelman-Dijkstra N' -> 'appelman-dijkstra', 'Moser RP Jr' -> 'moser', 'de Castro LF' -> 'de castro'."""
    parts = name.replace(",", " ").split()
    while len(parts) > 1 and (parts[-1].casefold().rstrip(".") in _NAME_SUFFIXES or re.fullmatch(r"[A-Z]{1,3}\.?", parts[-1])):
        parts.pop()
    return _fold(" ".join(parts)).strip()


def person_surname(display_name: str) -> str:
    """'Dr hab. Krzysztof Dowgierd' -> 'dowgierd', 'Prof. dr. Natasha Appelman-Dijkstra' -> 'appelman-dijkstra'."""
    parts = _HONORIFICS.sub("", display_name.strip()).split()
    return _fold(parts[-1]) if parts else ""


def _same_surname(label: str, cached: str) -> bool:
    a, b = _fold(label).split(), cached.split()
    return bool(a and b) and (a == b or a[-1] == b[-1])


# ---------------------------------------------------------------------------
# Extraction


def pmid_mentions(text: str) -> list[tuple[str, int]]:
    """(pmid, offset) for every PMID the text cites: pmid fields, 'PMID 123', PubMed URLs, pmids/citations arrays."""
    found = [(m.group(1) or m.group(2), m.start()) for m in _PMID_RE.finditer(text)]
    for m in _PMID_LIST_RE.finditer(text):
        found.extend((d.group(0), m.start(1) + d.start()) for d in re.finditer(r"\d{5,9}", m.group(1)))
    return sorted(set(found), key=lambda item: item[1])


def _string_end(text: str, start: int) -> int | None:
    quote, i = text[start], start + 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i
        if ch == "\n" and quote != "`":
            return None  # an apostrophe in prose, not a string
        i += 1
    return None


def _object_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of every {...} block, skipping braces inside strings and comments."""
    spans: list[tuple[int, int]] = []
    stack: list[int] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "\"'`":
            end = _string_end(text, i)
            i = i + 1 if end is None else end + 1
            continue
        if text.startswith("//", i):
            nl = text.find("\n", i)
            i = len(text) if nl < 0 else nl
            continue
        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            i = len(text) if close < 0 else close + 2
            continue
        if ch == "{":
            stack.append(i)
        elif ch == "}" and stack:
            spans.append((stack.pop(), i + 1))
        i += 1
    return spans


def _enclosing(spans: list[tuple[int, int]], offset: int, *, outside: tuple[int, int] | None = None) -> tuple[int, int] | None:
    candidates = [s for s in spans if s[0] < offset < s[1] and (outside is None or (s[0] < outside[0] and s[1] >= outside[1]))]
    return min(candidates, key=lambda s: s[1] - s[0]) if candidates else None


def _decode(raw: str) -> Any:
    if raw.startswith('"'):
        return json.loads(raw)
    if raw.startswith("'"):
        return raw[1:-1].replace("\\'", "'")
    if raw.startswith("["):
        return [json.loads(s) for s in re.findall(r'"(?:[^"\\]|\\.)*"', raw)]
    return int(raw)


def _fields(text: str, span: tuple[int, int], spans: list[tuple[int, int]]) -> dict[str, Any]:
    """Top-level fields of one object literal (JSON or TypeScript); nested objects are ignored."""
    start, end = span
    chars = list(text[start + 1 : end - 1])
    for s, e in spans:
        if start < s and e < end:
            chars[s - start - 1 : e - start - 1] = " " * (e - s)
    fields: dict[str, Any] = {}
    for m in _FIELD_RE.finditer("".join(chars)):
        fields.setdefault(m.group(1), _decode(m.group(2)))
    return fields


# ---------------------------------------------------------------------------
# Checks


def _author_list(value: Any) -> list[str]:
    items = value if isinstance(value, list) else str(value).split(",")
    names = [str(a).strip() for a in items]
    return [n for n in names if n and not re.fullmatch(r"(?i)et\.?\s*al\.?", n)]


def check_record(fields: dict[str, Any], entry: dict[str, Any], *, owner_name: str = "") -> list[str]:
    """What a structured citation (title/year/journal/authors/position next to a PMID) gets wrong against PubMed."""
    problems: list[str] = []
    title = fields.get("title")
    if isinstance(title, str) and title.strip() and title_overlap(title, entry["title"]) < TITLE_OVERLAP_MIN:
        problems.append(f"title {title!r} is not PubMed's {entry['title']!r}")
    year = fields.get("year")
    if isinstance(year, int) and year not in entry["years"]:
        problems.append(f"year {year} is not PubMed's {entry['year']}")
    journal = fields.get("journal")
    if isinstance(journal, str) and journal.strip() and not journal_matches(journal, entry):
        problems.append(f"journal {journal!r} is not PubMed's {entry['journal'] or entry.get('journalFull')!r}")
    authors = fields.get("authors")
    if authors:
        cached = entry["authors"]
        for i, claimed in enumerate(_author_list(authors)):
            if i >= len(cached) or author_surname(claimed) != author_surname(cached[i]):
                shown = ", ".join(cached[:6]) + (", ..." if len(cached) > 6 else "")
                problems.append(f"author #{i + 1} {claimed!r} does not match PubMed's author list: {shown}")
                break
    position = fields.get("position")
    if owner_name and position in ("first", "middle", "last"):
        problems.extend(_position_problems(owner_name, str(position), entry))
    return problems


def _position_problems(owner_name: str, position: str, entry: dict[str, Any]) -> list[str]:
    surname = person_surname(owner_name)
    cached = [author_surname(a) for a in entry["authors"]]
    matches = [i for i, s in enumerate(cached) if s == surname or s.split("-")[0] == surname.split("-")[0]]
    if not matches:
        return [f"{owner_name} is not among PubMed's authors"]
    last = len(cached) - 1
    ok = {"first": 0 in matches, "last": last in matches, "middle": any(0 < i < last for i in matches)}[position]
    return [] if ok else [f"{owner_name} is not the {position} author (PubMed position {matches[0] + 1} of {len(cached)})"]


def _label_names(surname: str, year: int, entry: dict[str, Any]) -> bool:
    return bool(entry["authors"]) and _same_surname(surname, author_surname(entry["authors"][0])) and year in entry["years"]


def check_labels(text: str, mentions: list[tuple[str, int]], cache: dict[str, dict[str, Any]]) -> list[tuple[int, str]]:
    """An author-year label must name the first author and year of the PMID next to it, or of a cached paper when no PMID is next to it."""
    problems: list[tuple[int, str]] = []
    for m in _LABEL_RE.finditer(text):
        surname, year = m.group(1), int(m.group(2))
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line_end = len(text) if line_end < 0 else line_end
        lo, hi = max(line_start, m.start() - LABEL_WINDOW_CHARS), min(line_end, m.end() + LABEL_WINDOW_CHARS)
        adjacent = [p for p, off in mentions if lo <= off <= hi and p in cache]
        pool = adjacent or list(cache)

        if any(_label_names(surname, year, cache[p]) for p in pool):
            continue
        if adjacent:
            actual = "; ".join(f"PMID {p} is {cache[p]['authors'][0] if cache[p]['authors'] else '?'} {cache[p]['year']}" for p in adjacent)
            problems.append((m.start(), f"label '{m.group(0).strip()}' does not match the PMID next to it ({actual})"))
        else:
            problems.append((m.start(), f"label '{m.group(0).strip()}' names no cached paper (first author + year); put the PMID next to it and refresh the cache"))
    return problems


def check_text(text: str, rel_path: str, cache: dict[str, dict[str, Any]]) -> list[Problem]:
    def line_of(offset: int) -> int:
        return text.count("\n", 0, offset) + 1

    problems: list[Problem] = []
    mentions = pmid_mentions(text)
    for pmid, offset in mentions:
        if pmid not in cache:
            problems.append(Problem(rel_path, line_of(offset), f"PMID {pmid} is not in backend/data/pubmed_cache.json (run python3 -m backend.scripts.refresh_pubmed_cache)"))

    if not rel_path.endswith(".md"):
        spans = _object_spans(text)
        seen: set[tuple[int, int]] = set()
        for pmid, offset in mentions:
            span = _enclosing(spans, offset)
            if span is None or span in seen or pmid not in cache:
                continue
            fields = _fields(text, span, spans)
            if str(fields.get("pmid")) != pmid:
                continue  # a PMID quoted in prose or a list, not the record's own
            seen.add(span)
            parent = _enclosing(spans, span[0], outside=span)
            owner = _fields(text, parent, spans).get("name", "") if parent and "position" in fields else ""
            for message in check_record(fields, cache[pmid], owner_name=str(owner)):
                problems.append(Problem(rel_path, line_of(offset), f"PMID {pmid}: {message}"))

    for offset, message in check_labels(text, mentions, cache):
        problems.append(Problem(rel_path, line_of(offset), message))
    return problems


def check_repository(repo: Path = REPO, cache: dict[str, dict[str, Any]] | None = None) -> list[Problem]:
    cache = load_cache() if cache is None else cache
    problems: list[Problem] = []
    for path in content_files(repo):
        problems.extend(check_text(path.read_text(encoding="utf-8"), path.relative_to(repo).as_posix(), cache))
    return problems


def label_targets(cache: dict[str, dict[str, Any]], repo: Path = REPO) -> set[str]:
    """Cached PMIDs that some author-year label in the content names (a paper cited by label alone stays in the cache)."""
    labels = {(m.group(1), int(m.group(2))) for path in content_files(repo) for m in _LABEL_RE.finditer(path.read_text(encoding="utf-8"))}
    return {p for p, entry in cache.items() if any(_label_names(s, y, entry) for s, y in labels)}


def referenced_pmids(repo: Path = REPO) -> set[str]:
    return {pmid for path in content_files(repo) for pmid, _ in pmid_mentions(path.read_text(encoding="utf-8"))}
