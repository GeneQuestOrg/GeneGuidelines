#!/usr/bin/env python3
"""Audit the live service as a visitor sees it, read-only, and fail on the classes of error an outside reviewer found on 2026-12-18.

    python3 scripts/audit_live.py [--base-url https://geneguidelines.genequest.org] [--strict-cache] [--skip-urls]

Checks, each against the public API (GET only):
- doctors: a score with no publications; an endorsement without a source URL; the same person twice (normalised name + country)
- every payload: placeholder strings (a standalone "country", ", UN", TODO, lorem, placeholder, example.com)
- listed diseases: guideline endpoints that 404 (meta and document always; the synthesis when the status says an AI draft exists)
- cited PMIDs: unknown to PubMed, or carrying a title that is not the paper's. The committed cache (backend/data/pubmed_cache.json) is used first and the rest is looked up with free PubMed esummary; --strict-cache fails on any PMID missing from the committed cache instead
- foundations: a URL that does not answer (HEAD, then GET, redirects followed, 8 s)

Exits 1 with a readable list when anything fails. Stdlib only; it reuses the stdlib-only helpers in backend/integrity and backend/shared/url_check.py so the rules match CI and the finders.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from backend.integrity.citations import TITLE_OVERLAP_MIN, load_cache, title_overlap  # noqa: E402
from backend.shared.url_check import url_resolves  # noqa: E402

DEFAULT_BASE = "https://geneguidelines.genequest.org"
_UA = {"User-Agent": "GeneGuidelines-live-audit/1.0", "Accept": "application/json"}
_ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
_PLACEHOLDERS = (
    (re.compile(r"\bTODO\b"), "TODO"),
    (re.compile(r"(?i)\blorem\b"), "lorem"),
    (re.compile(r"(?i)\bplaceholder\b"), "placeholder"),
    (re.compile(r"(?i)\bexample\.(?:com|org|net)\b"), "example.com"),
    (re.compile(r",\s*UN\b"), ", UN"),
)
_PMID_IN_TEXT = re.compile(r"(?i)\bPMID[:\s#]*(\d{4,9})\b")
_HONORIFICS = re.compile(r"^(?:(?:prof|professor|dr|doctor|hab|md|phd|mgr)\.?\s+)+", re.I)
_ENUM_FIELDS = {"scope"}
# Synthesis 404 is a legitimate "no guideline" state, unless the status pill says a draft exists.
_DRAFT_STATUSES = {"ai-draft"}


class Audit:
    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/")
        self.failures: dict[str, list[str]] = defaultdict(list)
        self.payloads: dict[str, Any] = {}

    def fail(self, check: str, message: str) -> None:
        self.failures[check].append(message)

    def get(self, path: str) -> tuple[int, Any]:
        url = f"{self.base}{path}"
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=30) as resp:
                    body = json.load(resp)
                    self.payloads[path] = body
                    return resp.status, body
            except urllib.error.HTTPError as exc:
                if exc.code < 500 or attempt == 2:
                    return exc.code, None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt == 2:
                    self.fail("api", f"GET {path} failed: {exc}")
                    return 0, None
            time.sleep(2 * (attempt + 1))
        return 0, None


# --- helpers ------------------------------------------------------------------------------------


def _strings(value: Any, key: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, str(k))
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v, key)


def _pmid_claims(value: Any) -> Iterator[tuple[str, str]]:
    """(pmid, claimed title or '') for every record with a pmid field and every 'PMID 123' in text."""
    if isinstance(value, dict):
        pmid = str(value.get("pmid") or "").strip()
        if pmid.isdigit():
            yield pmid, str(value.get("title") or "")
        for v in value.values():
            yield from _pmid_claims(v)
    elif isinstance(value, list):
        for v in value:
            yield from _pmid_claims(v)
    elif isinstance(value, str):
        for m in _PMID_IN_TEXT.finditer(value):
            yield m.group(1), ""


def _person_key(name: str, country: str) -> tuple[str, str]:
    folded = unicodedata.normalize("NFKD", _HONORIFICS.sub("", name.strip())).encode("ascii", "ignore").decode().casefold()
    tokens = [t for t in re.split(r"[^a-z]+", folded) if len(t) > 1]
    return " ".join(tokens), (country or "").strip().upper()


def _pubmed_lookup(pmids: list[str]) -> dict[str, str]:
    """pmid -> PubMed title for the PMIDs PubMed knows (free esummary, batches of 200)."""
    found: dict[str, str] = {}
    for i in range(0, len(pmids), 200):
        batch = pmids[i : i + 200]
        data = urllib.parse.urlencode({"db": "pubmed", "retmode": "json", "id": ",".join(batch)}).encode()
        with urllib.request.urlopen(urllib.request.Request(_ESUMMARY, data=data, headers=_UA), timeout=60) as resp:
            result = json.load(resp).get("result", {})
        for pmid in batch:
            record = result.get(pmid) or {}
            if record.get("title") and not record.get("error"):
                found[pmid] = str(record["title"])
        time.sleep(0.4)
    return found


# --- checks -------------------------------------------------------------------------------------


def check_diseases(audit: Audit) -> list[str]:
    status, diseases = audit.get("/api/diseases")
    if status != 200 or not isinstance(diseases, list):
        audit.fail("diseases", f"GET /api/diseases returned {status}")
        return []
    listed = [d for d in diseases if d.get("listed", True)]
    for d in listed:
        slug = d["slug"]
        required = ["", "/guideline", "/guideline/document", "/doctors", "/trials", "/foundations", "/source-documents", "/official-guideline"]
        if str(d.get("status") or "") in _DRAFT_STATUSES:
            required.append("/guideline-synthesis")
        for suffix in required:
            code, _ = audit.get(f"/api/diseases/{slug}{suffix}")
            if code != 200:
                audit.fail("guideline endpoints", f"{slug}: GET /api/diseases/{slug}{suffix} -> {code}")
        for optional in ("/guideline-synthesis", "/guideline-points", "/guideline-suggestions", "/synthesis-signals"):
            if f"/api/diseases/{slug}{optional}" not in audit.payloads:
                audit.get(f"/api/diseases/{slug}{optional}")
    return [d["slug"] for d in listed]


def check_doctors(audit: Audit, slugs: list[str]) -> None:
    for slug in slugs:
        body = audit.payloads.get(f"/api/diseases/{slug}/doctors") or {}
        for doc in body.get("doctors") or []:
            if doc.get("score") is not None and not doc.get("publications"):
                audit.fail("doctor score without publications", f"{slug}: {doc.get('name')} ({doc.get('slug')}) score {doc.get('score')}")
    _, directory = audit.get("/api/doctors")
    rows = directory if isinstance(directory, list) else []
    everyone = rows + [d for s in slugs for d in (audit.payloads.get(f"/api/diseases/{s}/doctors") or {}).get("doctors") or []]
    for doc in everyone:
        for e in doc.get("endorsements") or []:
            if not (isinstance(e, dict) and str(e.get("sourceUrl") or "").startswith(("https://", "http://"))):
                audit.fail("endorsement without source", f"{doc.get('name')} ({doc.get('slug')}): {e!r}")
    _duplicates(audit, "/api/doctors", rows)
    for slug in slugs:
        _duplicates(audit, f"/api/diseases/{slug}/doctors", (audit.payloads.get(f"/api/diseases/{slug}/doctors") or {}).get("doctors") or [])


def _duplicates(audit: Audit, where: str, rows: list[dict[str, Any]]) -> None:
    seen: dict[tuple[str, str], str] = {}
    for doc in rows:
        key = _person_key(str(doc.get("name") or ""), str(doc.get("country") or ""))
        if not key[0]:
            continue
        if key in seen:
            audit.fail("duplicate doctors", f"{where}: {doc.get('name')} ({doc.get('slug')}) and {seen[key]} — same name and country {key[1] or '?'}")
        else:
            seen[key] = f"{doc.get('name')} ({doc.get('slug')})"


def check_foundations(audit: Audit, skip_urls: bool) -> None:
    _, foundations = audit.get("/api/foundations")
    rows = foundations if isinstance(foundations, list) else []
    if skip_urls:
        return
    with ThreadPoolExecutor(max_workers=8) as pool:
        alive = list(pool.map(lambda f: url_resolves(str(f.get("url") or "")), rows))
    for f, ok in zip(rows, alive):
        if not ok:
            audit.fail("foundation URL does not answer", f"{f.get('name')} — {f.get('url') or '(no URL)'} — diseases: {', '.join(f.get('diseases') or [])}")


def check_placeholders(audit: Audit) -> None:
    for path, body in sorted(audit.payloads.items()):
        hits: set[str] = set()
        for key, text in _strings(body):
            stripped = text.strip()
            # scope="country" is a foundation's reach enum (the UI labels it); the bug was the raw word on a card, which the label tests guard.
            if stripped.casefold() == "country" and key not in _ENUM_FIELDS:
                hits.add(f"standalone 'country' in field {key!r}")
            if key in ("country", "countries") and stripped.upper() == "UN":
                hits.add(f"country 'UN' in field {key!r}")
            for pattern, label in _PLACEHOLDERS:
                m = pattern.search(text)
                if m:
                    start = max(0, m.start() - 40)
                    hits.add(f"{label} in field {key!r}: …{text[start : m.end() + 40]}…")
        for hit in sorted(hits):
            audit.fail("placeholder strings", f"{path}: {hit}")


def check_pmids(audit: Audit, strict_cache: bool) -> int:
    claims: dict[str, set[str]] = defaultdict(set)
    where: dict[str, str] = {}
    for path, body in audit.payloads.items():
        for pmid, title in _pmid_claims(body):
            claims[pmid].add(title)
            where.setdefault(pmid, path)
    cache = {p: e["title"] for p, e in load_cache().items()}
    missing = sorted(p for p in claims if p not in cache)
    if strict_cache:
        for p in missing:
            audit.fail("PMID not in the committed cache", f"PMID {p} (first seen in {where[p]})")
        known = cache
    else:
        known = {**cache, **_pubmed_lookup(missing)} if missing else cache
        for p in missing:
            if p not in known:
                audit.fail("PMID unknown to PubMed", f"PMID {p} (first seen in {where[p]})")
    for pmid, titles in sorted(claims.items()):
        real = known.get(pmid)
        for title in sorted(t for t in titles if t.strip()):
            if real and title_overlap(title, real) < TITLE_OVERLAP_MIN:
                audit.fail("PMID with a title that is not the paper's", f"PMID {pmid} in {where[pmid]}: shown {title!r}, PubMed {real!r}")
    return len(claims)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--strict-cache", action="store_true", help="fail on PMIDs missing from backend/data/pubmed_cache.json instead of asking PubMed")
    parser.add_argument("--skip-urls", action="store_true", help="do not re-check foundation URLs")
    args = parser.parse_args(argv)

    audit = Audit(args.base_url)
    slugs = check_diseases(audit)
    check_doctors(audit, slugs)
    check_foundations(audit, args.skip_urls)
    audit.get("/api/trials")
    check_placeholders(audit)
    pmid_count = check_pmids(audit, args.strict_cache)

    print(f"Live audit of {audit.base}: {len(slugs)} listed disease(s), {len(audit.payloads)} payload(s), {pmid_count} cited PMID(s).")
    if not audit.failures:
        print("OK — no failures.")
        return 0
    total = sum(len(v) for v in audit.failures.values())
    print(f"FAILED — {total} problem(s):")
    for check, messages in sorted(audit.failures.items()):
        print(f"\n[{check}] {len(messages)}")
        for message in messages:
            print(f"  - {message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
