"""Dedup of the same real person split across PubMed author clusters (no DB).

PubMed disambiguation fragments one person into several author_key clusters, which surfaced
flagship experts (Hsiao, Appelman-Dijkstra) and others (Collins, Boyce) two or three times in the
public directory. _dedup_finder_docs collapses them; the seed↔finder loose-name match merges a
curated seed row with its middle-initial finder variant.
"""
from __future__ import annotations

from backend.doctor_catalog import (
    _dedup_finder_docs,
    _finder_index_matching_seed,
    _loose_name_key,
)


def _row(slug: str, name: str, country: str = "US", score: int = 5, **extra) -> dict:
    return {"slug": slug, "name": name, "country": country, "score": score,
            "diseases": ["fd"], "pubmedRole": "unknown", **extra}


def test_loose_name_key_collapses_middle_initial() -> None:
    assert _loose_name_key("Edward Hsiao") == _loose_name_key("Edward C Hsiao")
    assert _loose_name_key("Edward C. Hsiao") == "edward hsiao"
    # Single-token names never loose-match (too collision-prone).
    assert _loose_name_key("Collins") == ""


def test_dedup_collapses_same_name_same_country() -> None:
    rows = [
        _row("m-t-collins", "Michael T Collins", score=64),
        _row("michael-collins", "Michael Collins", score=40),
    ]
    out = _dedup_finder_docs(rows)
    assert len(out) == 1
    # The merge keeps the higher score.
    assert out[0]["score"] == 64


def test_dedup_keeps_same_surname_different_country_separate() -> None:
    # Two different people who happen to share a surname must NOT be fused.
    rows = [
        _row("j-smith-us", "John Smith", country="US"),
        _row("j-smith-gb", "John Smith", country="GB"),
    ]
    out = _dedup_finder_docs(rows)
    assert len(out) == 2


def test_dedup_merges_identical_slug_regardless_of_country() -> None:
    rows = [
        _row("orcid:0000-0001", "Alison Boyce", country="US", score=64),
        _row("orcid:0000-0001", "Alison M Boyce", country="", score=10),
    ]
    out = _dedup_finder_docs(rows)
    assert len(out) == 1


def test_seed_matches_finder_middle_initial_variant() -> None:
    # The regression: curated "Edward Hsiao" seed must merge with finder "Edward C Hsiao".
    seed = _row("hsiao", "Dr. Edward Hsiao")
    finder = [_row("edward-c-hsiao", "Edward C Hsiao")]
    assert _finder_index_matching_seed(seed, finder, set()) == 0


# --- a curated seed takes a finder row's papers only when it is the same person ----------------
# The merge used to match on the name alone and then labelled the result "Verified identity": a namesake's PubMed record could become a curated doctor's publication list. Now the two must not name different countries, and must name the same one or share a paper.


def _paper(pmid: str) -> dict:
    return {"pmid": pmid, "title": "t", "year": 2020, "position": "last"}


def test_seed_does_not_take_a_namesake_from_another_country() -> None:
    seed = _row("riminucci", "Prof. Mara Riminucci", country="IT")
    finder = [_row("riminucci-m-us", "Mara Riminucci", country="US")]
    assert _finder_index_matching_seed(seed, finder, set()) is None


def test_seed_does_not_take_a_finder_row_of_unknown_country_on_the_name_alone() -> None:
    seed = _row("podstawski", "Dr. Mateusz Podstawski", country="PL")
    assert _finder_index_matching_seed(seed, [_row("podstawski-m", "Mateusz Podstawski", country="—")], set()) is None
    assert _finder_index_matching_seed(seed, [_row("podstawski-m", "Mateusz Podstawski", country="")], set()) is None


def test_a_shared_paper_identifies_a_finder_row_of_unknown_country() -> None:
    seed = _row("riminucci", "Prof. Mara Riminucci", country="IT", publications=[_paper("40781626")])
    finder = [_row("riminucci-m", "Mara Riminucci", country="—", publications=[_paper("17229001"), _paper("40781626")])]
    assert _finder_index_matching_seed(seed, finder, set()) == 0


def test_a_shared_paper_does_not_override_a_different_country() -> None:
    seed = _row("riminucci", "Prof. Mara Riminucci", country="IT", publications=[_paper("40781626")])
    finder = [_row("riminucci-m-us", "Mara Riminucci", country="US", publications=[_paper("40781626")])]
    assert _finder_index_matching_seed(seed, finder, set()) is None


def test_a_us_state_in_the_finder_country_counts_as_the_us_only_for_a_us_seed() -> None:
    finder = [_row("hsiao-e", "Edward C Hsiao", country="CA")]
    assert _finder_index_matching_seed(_row("hsiao", "Dr. Edward Hsiao", country="US"), finder, set()) == 0
    # For a seed outside the US the same "CA" could be Canada or California: unknown, so the name alone does not merge.
    assert _finder_index_matching_seed(_row("hsiao", "Dr. Edward Hsiao", country="NL"), finder, set()) is None


def test_the_same_profile_slug_still_matches() -> None:
    seed = _row("orcid-0000-0001", "Alison Boyce", country="US")
    assert _finder_index_matching_seed(seed, [_row("orcid-0000-0001", "Alison M Boyce", country="")], set()) == 0
