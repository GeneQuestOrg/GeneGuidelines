"""Every PMID in product content is the paper its title, year, journal, authors and labels say it is.

The seed once carried real PMIDs under invented titles ("verified" by a named specialist), a 2002 review dressed as a 2024 paper by a surgeon who did not write it, and "Boyce et al. 2019" for a consensus whose first author is Javaid. Each passed an existence check. This compares the claims to PubMed via the committed cache (backend/data/pubmed_cache.json), so CI needs no network. When it fails: fix the content, never the cache; for a new PMID run `python3 -m backend.scripts.refresh_pubmed_cache`.
"""

from __future__ import annotations

import pytest

from backend.integrity.citations import (
    CACHE_PATH,
    REPO,
    check_repository,
    check_text,
    content_files,
    load_cache,
    title_overlap,
)


@pytest.fixture(scope="module")
def cache() -> dict:
    return load_cache()


def test_every_citation_in_product_content_matches_pubmed(cache: dict) -> None:
    problems = check_repository(cache=cache)
    assert not problems, "citations that disagree with PubMed:\n  " + "\n  ".join(map(str, problems))


def test_the_scan_covers_seeds_frontend_copies_locales_and_public_docs() -> None:
    scanned = {p.relative_to(REPO).as_posix() for p in content_files()}
    for expected in (
        "backend/content_doctors.json",
        "backend/seed_guidelines.json",
        "backend/content_official_guidelines_seed.json",
        "frontend-public/src/data/citations.ts",
        "frontend-public/src/data/publicDoctors.ts",
        "frontend-public/src/locales/en/about.json",
        "frontend-public/src/locales/pl/about.json",
        "README.md",
        "VISION.md",
    ):
        assert expected in scanned, f"{expected} is not scanned for citations"
    assert not [p for p in scanned if ".test." in p or "/tests/" in p or "node_modules" in p]


def test_the_cache_was_written_by_the_refresh_script(cache: dict) -> None:
    assert CACHE_PATH.exists() and cache
    for pmid, entry in cache.items():
        assert pmid.isdigit(), pmid
        assert entry["title"] and isinstance(entry["authors"], list) and entry["year"] in entry["years"], pmid


# --- the check itself, on the shapes the fabrications took -------------------------------------


def _problems(text: str, path: str, cache: dict) -> list[str]:
    return [p.message for p in check_text(text, path, cache)]


def test_a_real_pmid_under_an_invented_paper_is_caught(cache: dict) -> None:
    """PMID 12065933 is Schoenau & Rauch, Horm Res 2002; the seed showed it as a 2024 Dowgierd paper on orthognathic surgery."""
    seed = """{"doctors": [{"slug": "dowgierd", "name": "Dr hab. Krzysztof Dowgierd", "publications": [
      {"pmid": "12065933", "title": "Orthognathic surgery in craniofacial fibrous dysplasia", "year": 2024, "journal": "J Craniomaxillofac Surg", "position": "first"}
    ]}]}"""
    found = _problems(seed, "backend/content_doctors.json", cache)
    assert any("title" in m for m in found)
    assert any("year 2024" in m for m in found)
    assert any("journal" in m for m in found)
    assert any("Dowgierd is not among PubMed's authors" in m for m in found)


def test_a_wrong_author_position_is_caught(cache: dict) -> None:
    """Riminucci is the last author of PMID 40781626 and Hsiao the 17th of 18 — swapping them must fail."""
    ts = """export const X = [{ slug: "hsiao", name: "Dr. Edward Hsiao", publications: [
      { pmid: "40781626", title: "Fibrous dysplasia/McCune-Albright syndrome: state-of-the-art advances, pathogenesis, and basic/translational research", year: 2025, journal: "Orphanet J Rare Dis", position: "last" },
    ] }];"""
    assert any("not the last author" in m for m in _problems(ts, "frontend-public/src/data/x.ts", cache))
    assert _problems(ts.replace('"last"', '"middle"'), "frontend-public/src/data/x.ts", cache) == []


def test_a_reordered_author_list_is_caught(cache: dict) -> None:
    ts = """{ pmid: "31196103", authors: "Boyce A, Javaid MK, Appelman-Dijkstra N, et al.", year: 2019 }"""
    assert any("author #1 'Boyce A'" in m for m in _problems(ts, "a.ts", cache))
    assert _problems(ts.replace("Boyce A, Javaid MK", "Javaid MK, Boyce A"), "a.ts", cache) == []


def test_an_author_year_label_must_name_the_first_author(cache: dict) -> None:
    wrong = '{"p": "The international consensus (Boyce et al. 2019, PMID 31196103) is the ground truth."}'
    right = wrong.replace("Boyce", "Javaid")
    assert any("does not match the PMID next to it" in m for m in _problems(wrong, "locales/en/x.json", cache))
    assert _problems(right, "locales/en/x.json", cache) == []
    # Without a PMID next to it the label must still name a cached paper.
    assert any("names no cached paper" in m for m in _problems('{"p": "see Boyce et al. 2019"}', "x.json", cache))
    assert _problems('{"p": "see Javaid et al. 2019"}', "x.json", cache) == []


def test_a_pmid_missing_from_the_cache_fails(cache: dict) -> None:
    assert any("not in backend/data/pubmed_cache.json" in m for m in _problems("PMID 99999999", "README.md", cache))


def test_a_pmid_quoted_in_prose_is_not_compared_with_the_surrounding_record(cache: dict) -> None:
    """A bio that mentions a PMID sits inside a doctor record whose own fields describe the doctor, not the paper."""
    seed = '{"slug": "r", "name": "Prof. Mara Riminucci", "title": "Professor of Pathology", "bio": "Last author of PMID 40781626."}'
    assert _problems(seed, "backend/content_doctors.json", cache) == []


@pytest.mark.parametrize(
    ("claimed", "ok"),
    [
        ("Best practice management guidelines for fibrous dysplasia/McCune-Albright syndrome (MAS section)", True),
        ("Orthognathic surgery in craniofacial fibrous dysplasia", False),
    ],
)
def test_title_overlap_threshold(claimed: str, ok: bool, cache: dict) -> None:
    assert (title_overlap(claimed, cache["31196103"]["title"]) >= 0.6) is ok
