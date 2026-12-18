"""Write backend/data/pubmed_cache.json from PubMed for every PMID the product content cites, then run the citation check.

The cache is what CI compares the product's citations against (backend/tests/test_citation_integrity.py), so CI never needs the network. Run this after adding or changing a citation, read the problems it prints, fix the content (never the cache), commit both.

    python3 -m backend.scripts.refresh_pubmed_cache            # add missing PMIDs, then check
    python3 -m backend.scripts.refresh_pubmed_cache --all      # re-fetch every cached PMID
    python3 -m backend.scripts.refresh_pubmed_cache --add 31527858   # a paper named by an author-year label only
    python3 -m backend.scripts.refresh_pubmed_cache --prune    # drop PMIDs nothing cites
    python3 -m backend.scripts.refresh_pubmed_cache --check    # no network, just the check

Free NCBI E-utilities esummary; NCBI_API_KEY raises the rate limit but is not needed. Exits non-zero when the check finds a problem.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from typing import Any

from backend.integrity.citations import CACHE_PATH, REPO, check_repository, label_targets, load_cache, referenced_pmids

_ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
_BATCH = 150


def _years(*dates: str) -> list[int]:
    return sorted({int(y) for d in dates for y in re.findall(r"\b(1[89]\d{2}|20\d{2})\b", d or "")})


def normalise(record: dict[str, Any]) -> dict[str, Any]:
    """The fields the check compares, from one esummary record. Book chapters (GeneReviews) list editors among the authors; only the chapter's authors count."""
    people = record.get("authors") or []
    authors = [a["name"].strip() for a in people if a.get("authtype", "Author") == "Author" and a.get("name")]
    if not authors:
        authors = [a["name"].strip() for a in people if a.get("name")]
    is_chapter = record.get("doctype") == "chapter"
    primary = record.get("docdate") if is_chapter else record.get("pubdate")
    years = _years(record.get("pubdate", ""), record.get("epubdate", ""), record.get("docdate", ""))
    primary_years = _years(primary or "")
    return {
        "title": str(record.get("title") or "").replace("\xa0", " ").strip(),
        "authors": authors,
        "year": primary_years[0] if primary_years else (years[0] if years else None),
        "years": years,
        "journal": str(record.get("source") or record.get("booktitle") or "").strip(),
        "journalFull": str(record.get("fulljournalname") or record.get("booktitle") or "").strip(),
    }


def fetch(pmids: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for i in range(0, len(pmids), _BATCH):
        batch = pmids[i : i + _BATCH]
        params = {"db": "pubmed", "retmode": "json", "id": ",".join(batch)}
        if os.environ.get("NCBI_API_KEY"):
            params["api_key"] = os.environ["NCBI_API_KEY"]
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(_ESUMMARY, data=data, headers={"User-Agent": "geneguidelines-citation-cache"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.load(resp)["result"]
        for pmid in batch:
            record = result.get(pmid) or {}
            if record.get("title") and not record.get("error"):
                out[pmid] = normalise(record)
            else:
                print(f"  NOT IN PUBMED  {pmid}: {record.get('error') or 'no record'}")
        time.sleep(0.4)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="re-fetch every PMID, not just the missing ones")
    parser.add_argument("--add", nargs="*", default=[], metavar="PMID", help="also cache these PMIDs")
    parser.add_argument("--prune", action="store_true", help="drop cached PMIDs that no content cites or names by an author-year label")
    parser.add_argument("--check", action="store_true", help="only run the check, no network")
    args = parser.parse_args(argv)

    if not args.check:
        cache = load_cache() if CACHE_PATH.exists() else {}
        wanted = referenced_pmids() | set(args.add)
        todo = sorted(wanted | set(cache)) if args.all else sorted(wanted - set(cache))
        if todo:
            print(f"fetching {len(todo)} PMID(s) from PubMed …")
            cache.update(fetch(todo))
        if args.prune:
            keep = wanted | label_targets(cache)
            cache = {p: v for p, v in cache.items() if p in keep}
        payload = {
            "_meta": {
                "source": "NCBI E-utilities esummary (db=pubmed)",
                "refreshed": dt.date.today().isoformat(),
                "writtenBy": "python3 -m backend.scripts.refresh_pubmed_cache",
            },
            **{p: cache[p] for p in sorted(cache, key=int)},
        }
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        # One record per line, so a refresh shows up in a diff as the papers that changed.
        lines = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in payload.items()]
        CACHE_PATH.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
        print(f"wrote {len(cache)} record(s) to {CACHE_PATH.relative_to(REPO)}")

    problems = check_repository()
    for problem in problems:
        print(f"  {problem}")
    print(f"{len(problems)} citation problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
