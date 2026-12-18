"""Public copy may not say that a named person or institution endorses, tests, reviews or works with us unless a source proves it.

about.json said two specialists "agreed to be among the first to test the platform"; they had only agreed to be named in a grant proposal for a different project, and nothing checked the sentence. Policy and allowlist: backend/data/people_claims.json. A failing sentence is either rewritten or added there verbatim with a source pointer someone else can check.
"""

from __future__ import annotations

import pytest

from backend.integrity.people_claims import REPO, ClaimMatcher, load_policy, scope_files, unsourced_claims


def test_no_unsourced_claim_about_a_named_person_in_public_copy() -> None:
    unsourced, bad_entries = unsourced_claims()
    assert not unsourced, (
        "sentences that pair a watched person or institution with endorsement/participation, with no source in backend/data/people_claims.json:\n  "
        + "\n  ".join(map(str, unsourced))
    )
    assert not bad_entries, "\n  ".join(["allowlist problems:", *bad_entries])


def test_the_scan_covers_locales_static_copy_and_public_docs_but_not_the_directory() -> None:
    scanned = {p.relative_to(REPO).as_posix() for p in scope_files()}
    for expected in ("frontend-public/src/locales/en/about.json", "frontend-public/src/locales/pl/about.json", "frontend-public/src/views/AboutView.tsx", "README.md", "VISION.md"):
        assert expected in scanned
    for excluded in ("backend/content_doctors.json", "frontend-public/src/data/publicDoctors.ts", "frontend-public/src/data/citations.ts"):
        assert excluded not in scanned


@pytest.fixture(scope="module")
def matcher() -> ClaimMatcher:
    return ClaimMatcher(load_policy())


@pytest.mark.parametrize(
    "sentence",
    [
        # The sentences that were on the live About page until 2026-12-18 (EN and PL).
        "Two specialists working on fibrous dysplasia and McCune–Albright syndrome have agreed to be among the first to test the platform — one at Sapienza University of Rome, one at UCSF.",
        "Dwóch specjalistów zajmujących się dysplazją włóknistą i zespołem McCune'a–Albrighta zgodziło się być wśród pierwszych, którzy przetestują platformę — jeden na Uniwersytecie Sapienza w Rzymie, drugi w UCSF.",
        # The provenance the 2026-05 seed invented.
        "Paragraph verified by Dr. Appelman-Dijkstra.",
        "Consensus by Dr. Hsiao and Prof. Riminucci.",
        "Dr Kaplan advises the foundation on FOP.",
        "Prof. Riminucci współpracuje z fundacją.",
        "The FDMAS Alliance endorses this directory.",
    ],
)
def test_a_participation_claim_is_flagged(matcher: ClaimMatcher, sentence: str) -> None:
    assert matcher.why(sentence) is not None


@pytest.mark.parametrize(
    "sentence",
    [
        "The 2019 international consensus (Javaid et al.) is the ground truth for FD/MAS.",
        "Dr hab. Krzysztof Dowgierd operates in Olsztyn.",
        "Clinicians rate or flag each paragraph; nobody signs off.",
        "Lekarze mogą ocenić akapit.",
    ],
)
def test_a_neutral_sentence_is_not_flagged(matcher: ClaimMatcher, sentence: str) -> None:
    assert matcher.why(sentence) is None
